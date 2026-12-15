"""fv_calc runtime (finalization STATUS 4c): the faster readers return exactly what the plain computations return."""
import random

from statsplusplus.evaluation import surplus
from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT
from statsplusplus.models.outcome import EmpiricalOutcomeDist


def _scan_quantile(d: EmpiricalOutcomeDist, q: float) -> float:
    q = min(1.0, max(0.0, q))
    acc = 0.0
    for w, v in zip(d.weights, d.values):
        acc += w
        if acc >= q - 1e-12:
            return v
    return d.values[-1]


def _dist(weights, values):
    return EmpiricalOutcomeDist(floor_war=values[0], ceiling_war=values[-1], values=tuple(values), weights=tuple(weights),
                                war_contributor=0.2, war_regular=1.0, war_star=3.0)


def test_quantile_bisect_equals_the_running_scan():
    rng = random.Random(7)
    for n in (1, 2, 9, 64, 512):
        vals = sorted(rng.uniform(-2, 6) for _ in range(n))
        raw = [rng.random() for _ in range(n)]
        tot = sum(raw)
        for weights in ([r / tot for r in raw], [1.0 / n] * n):
            d = _dist(weights, vals)
            for q in [k / 200 for k in range(-5, 206)] + [(k + 0.5) / 9 for k in range(9)]:
                assert d.quantile(q) == _scan_quantile(d, q)


def test_quantile_with_a_negative_weight_falls_back_to_the_scan():
    d = _dist([0.6, -0.1, 0.5], [0.0, 1.0, 2.0])
    for q in (0.0, 0.5, 0.55, 0.6, 1.0):
        assert d.quantile(q) == _scan_quantile(d, q)


def _fresh_ladder(war_floor):
    pts = [(float(fv), w) for fv, w in surplus.sub40_rungs(war_floor).items()]
    pts += [(float(fv), surplus._peak_war_ladder(float(fv), "SS")) for fv in (40, 45, 50, 55, 60, 65, 70, 80)]
    return sorted(pts)


def test_the_kept_ladder_equals_a_fresh_build_and_follows_the_table(monkeypatch):
    for floor in (None, -2.0, -1.06, -0.4):
        assert surplus._ladder_points("SS", None, floor) == _fresh_ladder(floor)
        assert surplus._ladder_points("SP", None, floor) == _fresh_ladder(floor)
    before = surplus.peak_war_from_fv(57.0, "SS")
    changed = dict(FV_TO_PEAK_WAR_DEFAULT)
    changed[55] = changed[55] + 0.5
    monkeypatch.setattr(surplus, "FV_TO_PEAK_WAR_DEFAULT", changed)
    assert surplus._ladder_points("SS", None, None) == _fresh_ladder(None)
    assert surplus.peak_war_from_fv(57.0, "SS") != before
