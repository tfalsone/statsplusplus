"""Established pitchers on the run spine (pitcher-evaluation step 7): spine tool WAR and per-tool development."""
from __future__ import annotations

import pytest

from statsplusplus.evaluation import pitcher_runs as pr
from statsplusplus.models.development import BlendedAge
from statsplusplus.models.pitcher_runs import PitcherRunSpace, PitcherWarPath
from tests._pitcher_fixture import synthetic_space


def _space() -> PitcherRunSpace:
    return synthetic_space(movement_tool="movement", has_pbabip=False)


def _ages(g: float) -> dict[int, BlendedAge]:
    return {a: BlendedAge(a, g if a <= 26 else 0.0, 0.0, {}, {}, "prior", 0.0, 0) for a in range(17, 27)}


def test_now_is_the_spine_at_the_current_ratings_and_development_closes_each_gap():
    space = _space()
    cur = {"stuff": 50.0, "movement": 50.0, "control": 45.0}
    pot = {"stuff": 60.0, "movement": 50.0, "control": 55.0}
    path = pr.war_path(space, cur=cur, pot=pot, pbabip=None, sp=True, stamina=None, age=23,
                       tool_ages={t: _ages(0.2) for t in pr.DEV_TOOLS})
    assert path.now == pytest.approx(pr.peak_war(space, {**cur, "pbabip": None}, True, None))
    assert path.gap == pytest.approx(20.0 / 3)
    seq = [path.at(a) for a in range(23, 30)]
    assert all(b >= a for a, b in zip(seq, seq[1:])) and seq[-1] > seq[0]          # growth only, toward potential
    flat = pr.war_path(space, cur=cur, pot=cur, pbabip=None, sp=True, stamina=None, age=23,
                       tool_ages={t: _ages(0.2) for t in pr.DEV_TOOLS})
    assert flat.gap == 0.0 and all(flat.at(a) == pytest.approx(flat.now) for a in range(23, 30))


def test_compute_player_value_reads_the_spine_for_an_established_pitcher():
    from statsplusplus.evaluation.player_value import compute_player_value
    kw = dict(fv_continuous=0.0, bucket="RP", age=29, level="MLB", composite=55, ceiling=55, career_ip=400.0,
              dpw=8_000_000, min_sal=700_000, years_control=2)
    base = compute_player_value(**kw)
    spine = compute_player_value(pitcher_war=PitcherWarPath(29, 1.7, 0.0, {}), **kw)
    assert spine["tool_war"] == pytest.approx(1.7) and spine["peak_war"] == pytest.approx(1.7)
    assert base["tool_war"] != pytest.approx(1.7)
