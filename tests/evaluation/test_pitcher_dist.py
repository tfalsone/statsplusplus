"""Development paths (generic engine) and the pitcher outcome distribution built on them."""
from __future__ import annotations

import math
import random
from typing import Any

import pytest

from statsplusplus.evaluation import development_paths as dp
from statsplusplus.evaluation import development_tools as dt
from statsplusplus.evaluation import pitcher_dist as pd
from statsplusplus.evaluation import pitcher_runs as pr
from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT
from statsplusplus.evaluation.facet_runs import saturate_war
from statsplusplus.models.development import PitcherToolRates
from statsplusplus.models.outcome import EmpiricalOutcomeDist
from tests.evaluation.test_pitcher_runs import _league


def _rows(k: int, n: int = 128, seed: int = 4) -> tuple[dt.Row, ...]:
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        f = rng.gauss(0, 1)
        row: list[float] = []
        for _ in range(k):
            g = 0.12 + 0.08 * (0.5 * f + 0.85 * rng.gauss(0, 1))
            r = -0.05 + 0.3 * (g - 0.12) + 0.04 * rng.gauss(0, 1)
            row += [min(g, 1 + r), r]
        out.append(tuple(row))
    return tuple(out)


def _table(k: int = 3, start: int = 19, last: int = 26, n: int = 512) -> dp.PathTable:
    return dp.build_path_table({a: _rows(k, seed=a) for a in range(17, 27)}, start, last, k=k, n_paths=n)


# ---------------------------------------------------------------------------
# development_paths (generic)
# ---------------------------------------------------------------------------

def test_the_table_is_deterministic_and_has_one_draw_per_path_and_year() -> None:
    a, b = _table(), _table()
    assert a == b and a.n == 512 and a.years == 8 and a.k == 3
    assert all(len(y) == 512 for y in a.draws) and all(len(r) == 6 for y in a.draws for r in y[:3])


def test_progress_follows_the_gap_recursion() -> None:
    rows = {19: ((0.5, -0.1, 0.2, 0.0),), 20: ((0.5, 0.0, 0.1, -0.2),)}          # one row per age, two ratings
    t = dp.build_path_table(rows, 19, 20, k=2, n_paths=4)
    assert t.n == 4 and all(p == t.progress[0] for p in t.progress)
    # rating 1: year 1 closes .5 of the gap and cuts .1 of it (gap x .4); year 2 closes .5 of what is left: F = .5 + .5 * .4
    assert t.growth[0][0] == pytest.approx(0.5 + 0.5 * 0.4) and t.revision[0][0] == pytest.approx(-0.1 + 0.0)
    # rating 2: gap x (1 + 0 - .2) = .8, then .1 of it: F = .2 + .1 * .8
    assert t.growth[0][1] == pytest.approx(0.2 + 0.1 * 0.8) and t.revision[0][1] == pytest.approx(0.0 + -0.2 * 0.8)


def test_no_development_after_the_last_age_and_for_ages_without_rows() -> None:
    t = dp.build_path_table({}, 27, 26, k=3, n_paths=8)
    assert t.years == 0 and all(p == (0.0, 0.0, 0.0) for p in t.progress)
    assert dp.peak_ratings(t, [40, 45, 50], [60, 60, 60])[0] == (40.0, 45.0, 50.0)


def test_progress_is_limited_to_zero_one_and_peaks_stay_between_current_and_potential() -> None:
    wild = ((0.9, 0.6, -0.5, -0.3, 0.9, 0.9),)
    t = dp.build_path_table({a: wild for a in range(17, 27)}, 17, 26, k=3, n_paths=4)
    assert t.growth[0][0] > 1.0 and t.growth[0][1] < 0.0                          # raw progress is outside [0, 1] ...
    assert all(0.0 <= v <= 1.0 for p in t.progress for v in p)                    # ... the bounded one never is
    peaks = dp.peak_ratings(t, [40.0, 45.0, 50.0], [60.0, 70.0, 85.0])
    for pk in peaks:
        assert 40.0 <= pk[0] <= 60.0 and 45.0 <= pk[1] <= 70.0 and 50.0 <= pk[2] <= 80.0


def test_one_rating_hitter_shaped_vector_runs_through_the_same_core() -> None:
    t = _table(k=1, start=20, last=25)
    assert t.k == 1 and all(len(p) == 1 for p in t.progress) and t.years == 6
    peaks = dp.peak_ratings(t, [45.0], [65.0])
    assert all(45.0 <= pk[0] <= 65.0 for pk in peaks)
    mean = sum(pk[0] for pk in peaks) / len(peaks)
    assert 45.0 < mean < 65.0
    assert dp.peak_ratings(t, [65.0], [60.0])[0] == (65.0,)                        # no gap: the rating stays


def test_every_row_is_drawn_equally_often_each_year_and_years_are_paired_independently() -> None:
    rows = {a: _rows(3, seed=a) for a in range(17, 27)}
    t = dp.build_path_table(rows, 17, 26, k=3)
    for y in range(t.years):
        counts: dict[dt.Row, int] = {}
        for r in t.draws[y]:
            counts[r] = counts.get(r, 0) + 1
        assert len(counts) == 128 and set(counts.values()) == {4}                  # 512 paths over 128 rows: exactly 4 each
    # independent pairing: the first two years' draws are not a function of each other
    pairs = {(t.draws[0][p], t.draws[1][p]) for p in range(512)}
    assert len(pairs) > 400
    # the drawn rows reproduce the sample's means and correlations exactly
    g_rows, _ = dt.correlations(rows[17])
    g_draw, _ = dt.correlations(t.draws[0])
    assert all(abs(g_rows[k] - g_draw[k]) < 1e-9 for k in g_rows)
    odd = dp.build_path_table({19: _rows(3, 100, 5)}, 19, 19, k=3, n_paths=512)      # 512 / 100: balanced to within one draw
    cnt = [sum(1 for r in odd.draws[0] if r == row) for row in set(odd.draws[0])]
    assert max(cnt) - min(cnt) <= 1


# ---------------------------------------------------------------------------
# empirical marginals and the assignment by rank
# ---------------------------------------------------------------------------

def test_weighted_marginal_is_evenly_spaced_and_keeps_the_weighted_mean() -> None:
    rng = random.Random(3)
    pts = [(rng.gauss(0.1, 0.2), rng.uniform(1, 20)) for _ in range(5000)]
    m = dt.weighted_marginal(pts, 128)
    assert len(m) == 128 and list(m) == sorted(m)
    wmean = sum(v * w for v, w in pts) / sum(w for _, w in pts)
    assert sum(m) / 128 == pytest.approx(wmean, abs=0.005)
    assert dt.weighted_marginal([], 8) == () and dt.weighted_marginal([(1.0, 0.0)], 8) == ()
    assert dt.weighted_marginal([(0.0, 1.0), (1.0, 3.0)], 4) == (0.0, 1.0, 1.0, 1.0)      # cumulative weight 1/8, 3/8, 5/8, 7/8


def test_mix_marginals_weights_the_parts() -> None:
    a, b = tuple([0.0] * 128), tuple([1.0] * 128)
    mix = dt.mix_marginals([(0.25, a), (0.75, b)], 128)
    assert sum(mix) / 128 == pytest.approx(0.75, abs=0.01) and len(mix) == 128
    assert dt.mix_marginals([(1.0, a)], 16) == tuple([0.0] * 16)


def test_rank_u_gives_ties_the_average_rank() -> None:
    assert dt.rank_u([3.0, 1.0, 2.0]) == pytest.approx([5 / 6, 1 / 6, 0.5])
    assert dt.rank_u([1.0, 1.0, 2.0, 3.0]) == pytest.approx([0.25, 0.25, 0.625, 0.875])


def test_strict_rank_order_breaks_ties_per_seed() -> None:
    vals = [0.0] * 6 + [1.0, 2.0]
    o1 = dt.rank_order_strict(vals, seed=1)
    assert o1[-2:] == [6, 7] and sorted(o1[:6]) == list(range(6))
    assert dt.rank_order_strict(vals, seed=1) == o1 and dt.rank_order_strict(vals, seed=2) != o1


def test_assign_by_rank_gives_each_coordinate_its_marginal_and_keeps_the_rank_correlations() -> None:
    rows = _rows(3, 128, 11)
    rngs = [random.Random(c) for c in range(6)]
    margs = [tuple(sorted(rngs[c].gauss(0.1 * c, 0.3) for _ in range(128))) for c in range(6)]
    margs = [tuple(min(v, 0.9) for v in m) for m in margs]
    out, missing = dt.assign_by_rank(rows, margs)
    assert missing == 0 and len(out) == 128
    for c in (1, 3, 5):                                        # revisions are never capped: exactly the marginal's values
        assert sorted(r[c] for r in out) == pytest.approx(sorted(margs[c]), abs=1e-4)
    for c in (0, 2, 4):                                        # growth: the marginal's values, some lowered by the cap
        assert all(r[c] <= 1 + r[c + 1] + 1e-9 for r in out)
    for i, j in ((0, 2), (0, 4), (2, 4)):
        before = dt._pearson(dt.rank_u([r[i] for r in rows]), dt.rank_u([r[j] for r in rows]))
        after = dt._pearson(dt.rank_u([r[i] for r in out]), dt.rank_u([r[j] for r in out]))
        assert after == pytest.approx(before, abs=0.03)
    keep, missing = dt.assign_by_rank(rows, [None] * 6)
    assert missing == 6 and keep == tuple(tuple(round(v, 4) for v in r) for r in rows)


# ---------------------------------------------------------------------------
# pitcher_dist
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def space() -> pr.PitcherRunSpace:
    s = pr.fit_pitcher_run_space(_league(), movement_tool="hra", has_pbabip=True)
    assert s is not None
    return s


@pytest.fixture(scope="module")
def tables() -> dict[int, dp.PathTable]:
    rates = PitcherToolRates("hra", "prior_only", {}, {"17-19": _rows(3, seed=1), "20-22": _rows(3, seed=2),
                                                         "23-24": _rows(3, seed=3), "25-26": _rows(3, seed=4)}, {})
    return pd.path_tables(rates, n_paths=256)


CUR = {"stuff": 40.0, "movement": 38.0, "control": 42.0}
POT = {"stuff": 60.0, "movement": 55.0, "control": 58.0}


def _dist(space: pr.PitcherRunSpace, tables: dict[int, dp.PathTable], cur: Any = CUR, pot: Any = POT, age: int = 20,
          sp: bool = True, bottom: str = "shrunk", residual_scale: float = 0.0) -> EmpiricalOutcomeDist:
    # The development paths alone (residual_scale=0); the talent residual is tested in test_talent_residual.py.
    return pd.pitcher_outcome(space, pd.table_for(tables, age), sp=sp, stamina=55.0, cur=cur, pot=pot, pbabip=50.0, bottom=bottom,
                              residual_scale=residual_scale)


def test_path_tables_cover_every_start_age_and_the_old_have_none(tables: dict[int, dp.PathTable]) -> None:
    assert sorted(tables) == list(range(17, 27)) and tables[17].years == 10 and tables[26].years == 1
    assert pd.table_for(tables, 30).years == 0 and pd.table_for(tables, 15) is tables[17]


def test_distribution_weights_sum_to_one_and_values_sit_between_floor_and_ceiling(space: pr.PitcherRunSpace,
                                                                                tables: dict[int, dp.PathTable]) -> None:
    d = _dist(space, tables)
    assert sum(d.weights) == pytest.approx(1.0) and list(d.values) == sorted(d.values)
    assert d.floor_war - 1e-9 <= d.values[0] and d.values[-1] <= d.ceiling_war + 1e-9
    assert d.floor_war <= d.mean_war <= d.ceiling_war
    assert sum(w for w, _ in d.points(9)) == pytest.approx(1.0) and len(d.points(9)) == 9
    assert d.p_at_least(d.floor_war - 1.0) == pytest.approx(1.0) and d.p_at_least(d.ceiling_war + 0.1) == 0.0
    qs = [d.quantile(q / 10) for q in range(11)]
    assert qs == sorted(qs)


def test_no_gap_or_no_development_is_a_point_mass(space: pr.PitcherRunSpace, tables: dict[int, dp.PathTable]) -> None:
    d = _dist(space, tables, cur=POT)
    assert d.is_point_mass and d.mean_war == pytest.approx(d.floor_war) and d.points(5) == [(1.0, d.values[0])]
    old = _dist(space, tables, age=31)
    assert old.is_point_mass and old.mean_war == pytest.approx(old.floor_war)


def test_the_distribution_agrees_with_the_spine_path_by_path(space: pr.PitcherRunSpace, tables: dict[int, dp.PathTable]) -> None:
    table = pd.table_for(tables, 20)
    d = _dist(space, tables)
    anchor = pr.anchor_of(space, True, "shrunk")
    peaks = dp.peak_ratings(table, [CUR[t] for t in pd.TOOLS], [POT[t] for t in pd.TOOLS])
    direct = sorted(saturate_war(pr.linear_war(space, {"stuff": p[0], "movement": p[1], "control": p[2], "pbabip": 50.0}, True, 55.0), anchor)
                    for p in peaks)
    assert list(d.values) == pytest.approx(direct, abs=1e-9)


def test_linear_form_is_the_spine(space: pr.PitcherRunSpace) -> None:
    for sp, st in ((True, 55.0), (False, 40.0), (True, None)):
        const, coef = pr.linear_form(space, sp, st, 47.0)
        for x in ((30.0, 45.0, 60.0), (20.0, 20.0, 20.0), (80.0, 70.0, 50.0)):
            tools = {"stuff": x[0], "movement": x[1], "control": x[2], "pbabip": 47.0}
            eff = pr.respond_tools(tools)       # the form is linear in the effective ratings (§6h response)
            assert (const + coef["stuff"] * float(eff["stuff"]) + coef["movement"] * float(eff["movement"])
                    + coef["control"] * float(eff["control"])) == pytest.approx(pr.linear_war(space, tools, sp, st))


def test_saturator_equals_saturate_war() -> None:
    anchor = {"sat_bot": -0.4, "sat_mid": 2.5, "sat_top": 7.0}
    f = pd._saturator(anchor)
    for w in (-6.0, -0.4, 0.0, 2.5, 3.0, 9.0, 20.0):
        assert f(w) == pytest.approx(saturate_war(w, anchor), abs=1e-12)


def test_shrunk_and_league_bottom_anchors_change_only_the_bust_end(space: pr.PitcherRunSpace, tables: dict[int, dp.PathTable]) -> None:
    lo = {"stuff": 25.0, "movement": 25.0, "control": 25.0}
    a, b = _dist(space, tables, cur=lo, pot=lo, bottom="shrunk"), _dist(space, tables, cur=lo, pot=lo, bottom="league")
    s = space.sat["SP"]
    assert (a.mean_war <= b.mean_war) == (s.sat_bot_shrunk <= s.sat_bot)
    top = _dist(space, tables, cur=POT, pot=POT, bottom="shrunk")
    assert top.mean_war == pytest.approx(_dist(space, tables, cur=POT, pot=POT, bottom="league").mean_war)


def test_mean_war_never_decreases_in_a_current_or_potential_rating(space: pr.PitcherRunSpace, tables: dict[int, dp.PathTable]) -> None:
    """The FV invariants: FV is the ladder grade of the mean, so the mean must be non-decreasing in every input."""
    base = _dist(space, tables).mean_war
    for t in pd.TOOLS:
        prev_c = prev_p = -1e9
        for step in range(0, 21, 4):
            m = _dist(space, tables, cur={**CUR, t: CUR[t] + step}).mean_war
            assert m >= prev_c - 1e-9
            prev_c = m
            m = _dist(space, tables, pot={**POT, t: POT[t] + step}).mean_war
            assert m >= prev_p - 1e-9
            prev_p = m
    assert _dist(space, tables, cur={t: v + 3 for t, v in CUR.items()}).mean_war > base
    assert _dist(space, tables, pot={t: v + 3 for t, v in POT.items()}).mean_war > base


def test_ladder_thresholds_and_probabilities(space: pr.PitcherRunSpace, tables: dict[int, dp.PathTable]) -> None:
    d = _dist(space, tables)
    assert (d.war_contributor, d.war_regular, d.war_star) == (FV_TO_PEAK_WAR_DEFAULT[40], FV_TO_PEAK_WAR_DEFAULT[50], FV_TO_PEAK_WAR_DEFAULT[60])
    assert d.star_prob <= d.regular_prob <= d.contributor_prob <= 1.0 and d.bust_prob == pytest.approx(1 - d.contributor_prob)
    assert d.nonbust_median_war >= d.war_contributor or d.contributor_prob == 0.0


def test_pbabip_is_fixed_not_developed(space: pr.PitcherRunSpace, tables: dict[int, dp.PathTable]) -> None:
    t = pd.table_for(tables, 20)
    hi = pd.pitcher_outcome(space, t, sp=True, stamina=55.0, cur=CUR, pot=POT, pbabip=70.0)
    lo = pd.pitcher_outcome(space, t, sp=True, stamina=55.0, cur=CUR, pot=POT, pbabip=30.0)
    shift = hi.floor_war - lo.floor_war
    assert shift > 0 and hi.ceiling_war - lo.ceiling_war > 0                      # more PBABIP lifts floor and ceiling alike
    none = pd.pitcher_outcome(space, t, sp=True, stamina=55.0, cur=CUR, pot=POT, pbabip=None)
    assert math.isfinite(none.mean_war)


# ---------------------------------------------------------------------------
# re-pairing and the per-age rows
# ---------------------------------------------------------------------------

def test_restore_dependence_keeps_each_coordinate_and_moves_the_correlations_to_the_target() -> None:
    target = _rows(3, 300, 21)
    rngs = [random.Random(c) for c in range(6)]
    skew = [tuple(sorted(math.exp(rngs[c].gauss(0, 1)) - 1.0 for _ in range(300))) for c in range(6)]
    mapped, _ = dt.assign_by_rank(target, skew)
    fixed = dt.restore_dependence(mapped, target)
    for c in (1, 3, 5):                                         # revisions: the same values, re-paired
        assert sorted(r[c] for r in fixed) == sorted(r[c] for r in mapped)
    tg, _ = dt.correlations(target)
    before, _ = dt.correlations(mapped)
    after, _ = dt.correlations(fixed)
    assert sum(abs(after[k] - tg[k]) for k in tg) <= sum(abs(before[k] - tg[k]) for k in tg) + 1e-9
    assert dt.restore_dependence(mapped, target) == fixed      # deterministic
    assert all(r[2 * t] <= 1 + r[2 * t + 1] + 1e-9 for r in fixed for t in range(3))


def test_rows_for_age_prefer_the_age_rows_then_the_band_rows() -> None:
    band = _rows(3, 128, 30)
    rates = PitcherToolRates("hra", "prior_only", {}, {"20-22": band}, {"20-22": "prior"})
    assert pd.rows_for_age(rates, 21) == band and pd.rows_for_age(rates, 20) == band
    assert pd.rows_for_age(rates, 17) is None and pd.rows_for_age(rates, 30) is None
    age21 = _rows(3, 128, 31)
    rates = PitcherToolRates("hra", "prior_only", {}, {"20-22": band}, {"20-22": "prior"}, joint_age={21: age21})
    assert pd.rows_for_age(rates, 21) == age21 and pd.rows_for_age(rates, 20) == band
