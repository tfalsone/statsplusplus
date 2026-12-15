"""Pitcher run spine (evaluation/pitcher_runs.py): fits, sign / t rule, monotonicity, no clamp, tails, role, IP, JSON."""
from __future__ import annotations

import random
from dataclasses import replace
from typing import Optional

import pytest

from statsplusplus.evaluation import pitcher_runs as pr
from statsplusplus.evaluation.constants import PITCHER_SAT_POOLED, PITCHER_SAT_SHRINK_K, PITCHER_SAT_SP_MIN_IP

from tests._pitcher_fixture import BABIP_PB, BB_CTRL, HR_MOV, K_CTRL, K_STUFF  # noqa: F401  (slopes the tests check)
from tests._pitcher_fixture import league as _league, season as _season  # noqa: F401


@pytest.fixture(scope="module")
def space() -> pr.PitcherRunSpace:
    s = pr.fit_pitcher_run_space(_league(), movement_tool="hra", has_pbabip=True)
    assert s is not None
    return s


def _term(space: pr.PitcherRunSpace, target: str, feature: str) -> Optional[pr.TermFit]:
    return next((t for t in space.rates[target].terms if t.feature == feature), None)


def test_rate_fits_recover_the_generating_slopes(space: pr.PitcherRunSpace) -> None:
    for target, feature, truth in (("K", "stuff", K_STUFF), ("K", "control", K_CTRL), ("BB", "control", BB_CTRL),
                                   ("HR", "movement", HR_MOV), ("BABIP", "pbabip", BABIP_PB)):
        t = _term(space, target, feature)
        assert t is not None, (target, feature)
        assert t.coef == pytest.approx(truth, rel=0.06), (target, feature)
        assert all(c * truth > 0 for c in t.season_coefs)


def test_spurious_term_fails_the_t_rule(space: pr.PitcherRunSpace) -> None:
    assert _term(space, "HR", "control") is None
    assert "control" in space.rates["HR"].dropped


def test_term_with_a_season_sign_flip_is_dropped() -> None:
    rng = random.Random(3)
    rows = [_season(rng, i, 2033, k_ctrl=K_CTRL) for i in range(250)] + [_season(rng, i, 2034, k_ctrl=-K_CTRL) for i in range(250)]
    s = pr.fit_pitcher_run_space(rows, movement_tool="hra", has_pbabip=True)
    assert s is not None
    assert _term(s, "K", "control") is None and "control" in s.rates["K"].dropped
    assert _term(s, "K", "stuff") is not None


def test_spine_is_monotone_in_every_tool(space: pr.PitcherRunSpace) -> None:
    base = {"stuff": 50.0, "movement": 50.0, "control": 50.0, "pbabip": 50.0}
    for tool in base:
        prev = None
        for v in range(20, 81, 5):
            w = pr.war9(space, {**base, tool: float(v)}, True)
            if prev is not None:
                assert w > prev, (tool, v)
            prev = w


def test_linear_spine_has_no_clamp_below_40(space: pr.PitcherRunSpace) -> None:
    ws = [pr.linear_war(space, {"stuff": float(v), "movement": float(v), "control": float(v), "pbabip": 50.0}, True, 55.0)
          for v in range(20, 61, 5)]
    steps = [b - a for a, b in zip(ws, ws[1:])]
    assert max(steps) - min(steps) < 1e-9              # exactly linear, from 20 to the response knot (60)
    assert ws[0] < space.sat["SP"].sat_bot < 0 < ws[-1]  # the bottom runs far below the anchor, unclamped


def _slope(space: pr.PitcherRunSpace, tool: str, lo: float, hi: float) -> float:
    base = {"stuff": 50.0, "movement": 50.0, "control": 50.0, "pbabip": 50.0}
    a = pr.linear_war(space, {**base, tool: lo}, True, 55.0)
    b = pr.linear_war(space, {**base, tool: hi}, True, 55.0)
    return (b - a) / (hi - lo)


def test_control_and_movement_slope_is_031_above_60_and_unchanged_below(space: pr.PitcherRunSpace) -> None:
    from statsplusplus.evaluation.constants import PITCHER_RESPONSE_KNOT, PITCHER_RESPONSE_SLOPE
    assert (PITCHER_RESPONSE_KNOT, PITCHER_RESPONSE_SLOPE) == (60.0, 0.31)
    for tool in ("control", "movement"):
        below = _slope(space, tool, 40.0, 60.0)
        assert _slope(space, tool, 20.0, 40.0) == pytest.approx(below)
        assert _slope(space, tool, 60.0, 80.0) == pytest.approx(0.31 * below)
        assert pr.respond(55.0) == 55.0 and pr.respond(70.0) == pytest.approx(63.1)
    assert _slope(space, "stuff", 60.0, 80.0) == pytest.approx(_slope(space, "stuff", 20.0, 40.0))   # stuff stays linear


def test_linear_form_prices_effective_ratings(space: pr.PitcherRunSpace) -> None:
    tools = {"stuff": 55.0, "movement": 72.0, "control": 66.0, "pbabip": 50.0}
    const, coef = pr.linear_form(space, True, 55.0, 50.0)
    eff = pr.respond_tools(tools)
    assert const + sum(coef[t] * float(eff[t]) for t in coef) == pytest.approx(pr.linear_war(space, tools, True, 55.0))


def test_both_tails_saturate_and_the_centre_is_kept(space: pr.PitcherRunSpace) -> None:
    a = space.sat["SP"]
    lo = {"stuff": 20.0, "movement": 20.0, "control": 20.0, "pbabip": 20.0}
    hi = {"stuff": 80.0, "movement": 80.0, "control": 80.0, "pbabip": 80.0}
    assert pr.linear_war(space, lo, True, 55.0) < a.sat_bot
    assert a.sat_bot <= pr.peak_war(space, lo, True, 55.0, "league") < a.sat_mid
    assert a.sat_bot_shrunk <= pr.peak_war(space, lo, True, 55.0) < a.sat_mid        # the default is the shrunk bottom
    assert a.sat_mid < pr.peak_war(space, hi, True, 55.0) <= a.sat_top
    # slope one at the centre: a linear WAR equal to the anchor's centre is unchanged
    from statsplusplus.evaluation.facet_runs import saturate_war
    assert saturate_war(a.sat_mid, pr.anchor_of(space, True)) == pytest.approx(a.sat_mid)
    ws = [pr.peak_war(space, {k: float(v) for k in lo}, True, 55.0) for v in range(20, 81, 5)]
    assert all(b > x for x, b in zip(ws, ws[1:]))      # still strictly increasing in the ratings


def test_starter_offset_is_the_role_difference(space: pr.PitcherRunSpace) -> None:
    t = {"stuff": 55.0, "movement": 50.0, "control": 45.0, "pbabip": 50.0}
    assert pr.war9(space, t, True) - pr.war9(space, t, False) == pytest.approx(space.delta_sp)
    assert space.delta_sp == pytest.approx(0.05, abs=0.02)


def test_league_without_hra_and_pbabip() -> None:
    s = pr.fit_pitcher_run_space(_league(years=(2033,), pbabip=False), movement_tool="movement", has_pbabip=False)
    assert s is not None and s.movement_tool == "movement" and not s.has_pbabip
    assert s.rates["BABIP"].terms == ()
    t = {"stuff": 55.0, "movement": 50.0, "control": 45.0}
    assert pr.war9(s, {**t, "pbabip": None}, True) == pytest.approx(pr.war9(s, {**t, "pbabip": 80.0}, True))
    assert _term(s, "HR", "movement") is not None
    assert pr.linear_war(s, {**t, "pbabip": None}, False, None) == pytest.approx(pr.war9(s, {**t, "pbabip": None}, False) * s.ip["RP"].mean_ip / 9)


def test_ip_volume_follows_the_stamina_slope(space: pr.PitcherRunSpace) -> None:
    sp = space.ip["SP"]
    assert 0.3 < sp.stamina_slope < 1.3
    assert pr.expected_ip(space, True, sp.mean_stamina + 10) - pr.expected_ip(space, True, sp.mean_stamina) == pytest.approx(10 * sp.stamina_slope)
    assert pr.expected_ip(space, True, None) == pytest.approx(sp.mean_ip)
    assert pr.expected_ip(space, True, 55.0) > pr.expected_ip(space, False, 55.0)


def test_saturation_falls_back_to_the_pooled_prior_below_the_floor() -> None:
    rows = _league(n=120, years=(2033,))
    sat = pr.fit_saturation([s for s in rows if not s.sp or s.ip < PITCHER_SAT_SP_MIN_IP][:30])
    assert sat["SP"].source == "prior" and sat["SP"].sat_bot == PITCHER_SAT_POOLED["SP"]["sat_bot"]
    assert sat["SP"].sat_bot_shrunk == sat["SP"].sat_bot and sat["SP"].bot_range is None
    full = pr.fit_saturation(_league(n=400, years=(2033,)))
    assert full["RP"].source == "league" and full["RP"].sat_bot < full["RP"].sat_mid < full["RP"].sat_top


def test_bottom_anchor_is_shrunk_toward_the_pooled_value_by_sample_size() -> None:
    full = pr.fit_saturation(_league(n=400, years=(2033,)))
    for role in ("SP", "RP"):
        a = full[role]
        w = a.n / (a.n + PITCHER_SAT_SHRINK_K)
        pooled = PITCHER_SAT_POOLED[role]["sat_bot"]
        assert a.sat_bot_w == pytest.approx(w, abs=1e-3) and a.sat_bot_pooled == pooled
        assert a.sat_bot_shrunk == pytest.approx(w * a.sat_bot + (1 - w) * pooled, abs=0.011)
        assert a.bot_range is not None and a.bot_range[0] <= a.sat_bot <= a.bot_range[1]
        assert a.mid_range is not None and a.top_range is not None
    assert pr.fit_saturation(_league(n=400, years=(2033,)))["SP"] == full["SP"]       # deterministic bootstrap


def test_anchor_of_serves_both_bottom_versions(space: pr.PitcherRunSpace) -> None:
    a = space.sat["SP"]
    assert pr.anchor_of(space, True, "league")["sat_bot"] == a.sat_bot
    assert pr.anchor_of(space, True)["sat_bot"] == pr.anchor_of(space, True, "shrunk")["sat_bot"] == a.sat_bot_shrunk
    assert pr.anchor_of(space, True, "league")["sat_top"] == pr.anchor_of(space, True)["sat_top"] == a.sat_top
    lo = {"stuff": 20.0, "movement": 20.0, "control": 20.0, "pbabip": 20.0}
    # a higher bottom anchor bends the bust end less far down, a lower one more
    up = pr.peak_war(space, lo, True, 55.0, "shrunk") >= pr.peak_war(space, lo, True, 55.0, "league")
    assert up == (a.sat_bot_shrunk >= a.sat_bot)


def test_json_round_trip(space: pr.PitcherRunSpace) -> None:
    raw = pr.space_to_json(space)
    back = pr.space_from_json(raw)
    assert back == space
    assert pr.space_from_json(None) is None
    assert pr.space_from_json({**raw, "version": 999}) is None
    assert pr.space_from_json({k: v for k, v in raw.items() if k != "rates"}) is None


def test_thin_season_is_ignored() -> None:
    rows = _league(n=250, years=(2033,)) + _league(n=20, years=(2034,))
    s = pr.fit_pitcher_run_space(rows, movement_tool="hra", has_pbabip=True)
    assert s is not None and s.seasons == (2033,)
    assert pr.fit_pitcher_run_space(_league(n=20, years=(2033,)), movement_tool="hra", has_pbabip=True) is None


def test_season_snapshots() -> None:
    seasons = {2033: ("2033-03-31", "2033-10-02", 2430), 2034: ("2034-03-30", "2034-10-02", 2431), 2035: ("2035-03-29", "2035-04-12", 191)}
    dates = ["2033-09-16", "2033-10-04", "2033-11-13", "2034-03-17", "2034-10-07", "2034-11-04", "2034-12-09", "2035-04-06"]
    got = pr.season_snapshots(seasons, dates, [("2034-11-04", "2034-12-09")])
    assert got == {2033: "2033-10-04", 2034: "2034-10-07"}          # the in-progress 2035 season is skipped
    # a switch that straddles the last game: the stats belong to the ratings before it
    eseasons = {2033: ("2033-03-30", "2033-10-02", 2754), 2034: ("2034-03-30", "2034-07-09", 1541), 2032: ("2032-04-02", "2032-10-04", 2594)}
    edates = ["2033-07-04", "2033-09-05", "2033-11-09", "2034-04-03"]
    assert pr.season_snapshots(eseasons, edates, [("2033-09-05", "2033-11-09")]) == {2033: "2033-09-05"}
    assert pr.season_snapshots({}, dates, []) == {}
    assert pr.season_snapshots(seasons, ["2030-01-01"], []) == {}


def test_missing_pbabip_rating_counts_as_the_league_mean(space: pr.PitcherRunSpace) -> None:
    t = {"stuff": 55.0, "movement": 50.0, "control": 45.0}
    mean_pb = space.rates["BABIP"].means["pbabip"]
    assert pr.xruns9(space, {**t, "pbabip": None}) == pytest.approx(pr.xruns9(space, {**t, "pbabip": mean_pb}))
    s2 = replace(space, rho=0.0)
    assert pr.xruns9(s2, {**t, "pbabip": 20.0}) == pytest.approx(pr.xruns9(s2, {**t, "pbabip": 80.0}))
