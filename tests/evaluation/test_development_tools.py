"""Pitcher development by tool: joint samples, correlations and the per-league reader (pure pieces and the service)."""
from __future__ import annotations

import math
import random
from types import SimpleNamespace
from typing import Any

import pytest

from statsplusplus.evaluation import development_tools as dt
from statsplusplus.evaluation.constants import PITCHER_JOINT_BANDS, PITCHER_JOINT_N
from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR
from statsplusplus.evaluation.service import pitcher_tool_rates


def _rows(n: int, seed: int = 1, shift: float = 0.0) -> list[dt.Row]:
    """Correlated player-years: a shared factor moves the three tools' growth, and each tool's revision moves with its growth."""
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        f = rng.gauss(0, 1)
        row: list[float] = []
        for k in range(3):
            g = 0.10 + shift + 0.06 * (0.6 * f + 0.8 * rng.gauss(0, 1)) * (1 + 0.2 * k)
            r = -0.05 + 0.4 * (g - 0.10) + 0.04 * rng.gauss(0, 1)
            row += [g, r]
        out.append(tuple(row))
    return out


def test_correlations_and_undefined_cases() -> None:
    rows = _rows(2000)
    g, r = dt.correlations(rows)
    assert 0.2 < g["stuff-movement"] < 0.6 and 0.2 < g["movement-control"] < 0.6
    assert set(g) == set(r) == {"stuff-movement", "stuff-control", "movement-control"}
    assert math.isnan(dt.correlations(rows[:2])[0]["stuff-control"])
    flat = [(0.1, -0.05, 0.1, -0.05, 0.1, -0.05)] * 10
    assert math.isnan(dt.correlations(flat)[0]["stuff-movement"])


def test_joint_sample_keeps_every_row_when_few_and_is_deterministic() -> None:
    rows = _rows(50)
    kept = dt.joint_sample(rows, 128)
    assert len(kept) == 50 and sorted(kept) == sorted(tuple(round(v, 4) for v in r) for r in rows)
    big = _rows(3000)
    a, b = dt.joint_sample(big, PITCHER_JOINT_N), dt.joint_sample(list(reversed(big)), PITCHER_JOINT_N)
    assert len(a) == PITCHER_JOINT_N and a == b


def test_kept_sample_reproduces_the_correlations_and_marginals() -> None:
    rows = _rows(3000)
    kept = dt.joint_sample(rows, PITCHER_JOINT_N)
    full_g, full_r = dt.correlations(rows)
    kg, kr = dt.correlations(kept)
    for key in full_g:
        assert abs(kg[key] - full_g[key]) <= 0.05 and abs(kr[key] - full_r[key]) <= 0.05
    for i in range(6):
        mu = sum(r[i] for r in rows) / len(rows)
        kmu = sum(r[i] for r in kept) / len(kept)
        sd = math.sqrt(sum((r[i] - mu) ** 2 for r in rows) / len(rows))
        ksd = math.sqrt(sum((r[i] - kmu) ** 2 for r in kept) / len(kept))
        assert abs(kmu - mu) <= 0.1 * sd and 0.85 <= ksd / sd <= 1.15
    assert all(row in {tuple(round(v, 4) for v in r) for r in rows} for row in kept)      # real player-years only


def test_mixture_follows_the_weights_and_keeps_the_structure() -> None:
    low, high = _rows(400, 2, -0.05), _rows(400, 3, +0.05)
    mix = dt.mix_joint([(0.75, low), (0.25, high)], PITCHER_JOINT_N)
    lowset = {tuple(round(v, 4) for v in r) for r in low}
    share_low = sum(1 for r in mix if r in lowset) / len(mix)
    assert 0.62 <= share_low <= 0.85            # membership follows the weights up to the moment-matching swaps
    target = 0.75 * sum(r[0] for r in low) / 400 + 0.25 * sum(r[0] for r in high) / 400
    assert sum(r[0] for r in mix) / len(mix) == pytest.approx(target, abs=0.005)       # the mixture mean is the weighted mean
    pool = [(0.75 / 400, r) for r in low] + [(0.25 / 400, r) for r in high]
    assert dt.mix_joint([(1.0, low)], 64) == dt.select_rows([(1.0 / 400, r) for r in low], 64)
    assert dt.mix_joint([], 10) == () and dt.mix_joint([(0.0, low)], 10) == ()
    full_g, _ = dt.correlations([r for _, r in pool])
    kg, _ = dt.correlations(mix)
    assert all(abs(kg[k] - full_g[k]) <= 0.06 for k in full_g)


# ---------------------------------------------------------------------------
# The reader
# ---------------------------------------------------------------------------

def _ages(g: float) -> dict[str, Any]:
    q = {"p05": -0.1, "p10": -0.05, "p25": 0.0, "p50": g, "p75": g * 2, "p90": g * 3, "p95": g * 4}
    return {a: {"growth": g, "revision": -0.05, "n_seasons": 1, "n_obs": 500, "n_players": 300, "growth_q": q, "revision_q": q}
            for a in range(17, 27)}


def _prior() -> dict[str, Any]:
    tools = {t: {"ages": _ages(0.05 + 0.01 * i), "spread": {"17-19": {"growth_sd": 0.01, "revision_sd": 0.01, "dof": 1}}}
             for i, t in enumerate(("stuff", "movement", "hra", "control"))}
    pts = tuple(_rows(60, 9))
    joint = {mt: {"17-19": {"n_obs": 900, "points": pts}} for mt in ("hra", "movement")}
    loo_pts = tuple(_rows(60, 10))
    loo = {"vMLB": {"tools": {t: {"ages": _ages(0.09)} for t in tools}, "joint": {mt: {"17-19": {"n_obs": 500, "points": loo_pts}} for mt in ("hra", "movement")}}}
    return {"version": 1, "sources": ({"league": "vMLB", "cycles": {2034: ["a -> b"]}},), "tools": tools, "joint": joint, "leave_one_out": loo}


def _raw(tool_names: tuple[str, ...], cycles: list[dict[str, str]]) -> dict[str, Any]:
    def season(g: float) -> dict[str, Any]:
        return {"season": 2034, "cycles": [], "n_obs": 400, "ages": {a: {"age": a, "n_obs": 400, "n_players": 200, "growth": g, "revision": -0.04,
                "growth_q": _ages(g)[17]["growth_q"], "revision_q": _ages(g)[17]["revision_q"]} for a in range(17, 27)}}
    tools = {t: {"tool": t, "status": "learned" if t in tool_names else "absent", "n_obs": 400, "seasons": [season(0.2)] if t in tool_names else []}
             for t in ("stuff", "movement", "hra", "control")}
    pts = [list(r) for r in _rows(128, 5, 0.08)]
    joint = [{"band": "17-19", "movement_tool": mt, "n_obs": 300, "n_players": 150, "corr_growth": {}, "corr_revision": {},
              "seasons": [{"season": 2034, "n_obs": 300, "points": pts}]} for mt in ("hra", "movement")]
    return {"pitchers": {"status": "learned", "cycles": cycles, "tools": tools, "joint": joint}}


def _read(raw: Any, movement_tool: str, prior: Any = None) -> Any:
    from statsplusplus.evaluation.development_tools import pitcher_tool_rates as f
    return f(raw, prior or _prior(), movement_tool, bands=PITCHER_JOINT_BANDS, s0=2.0, min_players=40, break_sds=2.0,
             joint_n=PITCHER_JOINT_N, joint_min_obs=40)


def test_league_without_rates_runs_on_the_prior_of_its_movement_tool() -> None:
    r = _read(None, "movement")
    assert r.movement_tool == "movement" and r.status == "prior_only"
    assert all(t.status == "prior_only" and t.seasons == 0 and t.w == 0.0 for t in r.tools.values())
    assert r.tools["movement"].ages[18].growth == pytest.approx(0.06)           # the prior's "movement", not "hra" (.07)
    assert _read(None, "hra").tools["movement"].ages[18].growth == pytest.approx(0.07)
    assert r.joint_source["17-19"] == "prior" and len(r.joint["17-19"]) == PITCHER_JOINT_N
    assert "20-22" not in r.joint and any("20-22" in n for n in r.notes)


def test_learned_league_blends_each_tool_with_weight_s_over_s_plus_two() -> None:
    r = _read(_raw(("stuff", "movement", "control"), [{"start": "x", "end": "y"}]), "movement")
    assert r.status == "blended"
    for slot, prior_g in (("stuff", 0.05), ("movement", 0.06), ("control", 0.08)):
        t = r.tools[slot]
        assert t.status == "blended" and t.seasons == 1 and t.w == pytest.approx(1 / 3)
        assert t.ages[18].growth == pytest.approx(t.w * 0.2 + (1 - t.w) * prior_g)
    assert r.joint_source["17-19"] == "blend"


def test_a_tool_the_league_does_not_rate_falls_back_to_the_prior_for_that_tool() -> None:
    r = _read(_raw(("stuff", "movement", "control"), [{"start": "x", "end": "y"}]), "hra")      # raw has no learned HRA
    assert r.tools["movement"].status == "prior_only" and r.tools["stuff"].status == "blended"
    assert r.tools["movement"].ages[18].growth == pytest.approx(0.07)


def test_source_league_blends_against_the_prior_built_without_its_own_seasons() -> None:
    r = _read(_raw(("stuff", "movement", "control"), [{"start": "a", "end": "b"}]), "movement")
    assert any("vMLB" in n for n in r.notes)
    assert r.tools["stuff"].ages[18].growth == pytest.approx((1 / 3) * 0.2 + (2 / 3) * 0.09)


def test_joint_blend_leans_toward_the_league_by_w() -> None:
    raw = _raw(("stuff", "movement", "control"), [{"start": "x", "end": "y"}])
    r = _read(raw, "hra")
    mean_g = sum(row[0] for row in r.joint["17-19"]) / len(r.joint["17-19"])
    own = sum(row[0] for row in _rows(128, 5, 0.08)) / 128
    pri = sum(row[0] for row in _rows(60, 9)) / 60
    assert mean_g == pytest.approx(own / 3 + pri * 2 / 3, abs=0.02)


def test_service_picks_the_movement_tool_from_the_spine_then_from_the_stored_rates() -> None:
    raw = _raw(("stuff", "hra", "control"), [{"start": "x", "end": "y"}])
    ctx = SimpleNamespace(development_rates=raw, tool_weights={"pitcher_run_space": {"movement_tool": "movement"}})
    assert pitcher_tool_rates(ctx).movement_tool == "movement"
    assert pitcher_tool_rates(SimpleNamespace(development_rates=raw, tool_weights=None)).movement_tool == "hra"
    none = SimpleNamespace(development_rates=_raw(("stuff", "movement", "control"), []), tool_weights={})
    assert pitcher_tool_rates(none).movement_tool == "movement"
    empty = pitcher_tool_rates(SimpleNamespace(development_rates=None, tool_weights=None))
    assert empty.status == "prior_only" and empty.movement_tool == "movement" and set(empty.joint) == {"17-19", "20-22", "23-24", "25-26"}


def test_the_shipped_prior_has_both_movement_definitions_and_every_band() -> None:
    p = PITCHER_TOOL_PRIOR
    assert set(p["tools"]) == {"stuff", "movement", "hra", "control"} and set(p["joint"]) == {"hra", "movement"}
    for mt in ("hra", "movement"):
        assert set(p["joint"][mt]) == {"17-19", "20-22", "23-24", "25-26"}
        for band, node in p["joint"][mt].items():
            assert 40 <= len(node["points"]) <= PITCHER_JOINT_N and all(len(r) == 6 for r in node["points"])
    assert set(p["leave_one_out"]) == {"vMLB", "PPL"}
    for lg, node in p["leave_one_out"].items():
        assert set(node["tools"]) == {"stuff", "movement", "hra", "control"} and set(node["joint"]) == {"hra", "movement"}
    # movement and HRA differ (design.md 2.4): the prior must keep them apart
    assert p["tools"]["movement"]["ages"][18]["growth"] != p["tools"]["hra"]["ages"][18]["growth"]


# ---------------------------------------------------------------------------
# rates version 8: per-age marginals
# ---------------------------------------------------------------------------

def _marg(season: int, band: str, value: float, age: Any = None) -> dict[str, Any]:
    return {"season": season, "band": band, "n_obs": 60, "growth": [value] * 128, "revision": [-0.05] * 128, "age": age}


def _with_marginals(raw: dict[str, Any], margs: list[dict[str, Any]]) -> dict[str, Any]:
    for t in ("stuff", "movement", "control"):
        raw["pitchers"]["tools"][t]["marginals"] = margs
    return raw


def test_an_age_with_its_own_marginal_gets_it_and_an_age_without_uses_the_band() -> None:
    raw = _with_marginals(_raw(("stuff", "movement", "control"), [{"start": "x", "end": "y"}]),
                          [_marg(2034, "17-19", 0.10), _marg(2034, "17-19", 0.30, 18)])
    prior = _prior()
    prior["marginals"] = {t: {"17-19": {"growth": (0.20,) * 128, "revision": (-0.05,) * 128}} for t in ("stuff", "movement", "hra", "control")}
    r = _read(raw, "movement", prior)
    w = r.tools["stuff"].w
    mean = lambda rows: sum(x[0] for x in rows) / len(rows)                      # noqa: E731
    assert r.age_source[18] == "age" and r.age_source[17] == r.age_source[19] == "band"
    assert mean(r.joint_age[18]) == pytest.approx(w * 0.30 + (1 - w) * 0.20, abs=1e-3)
    assert mean(r.joint_age[17]) == pytest.approx(w * 0.10 + (1 - w) * 0.20, abs=1e-3)
    assert r.joint_age[17] == r.joint["17-19"]                                   # band fallback: the band's rows
    from statsplusplus.evaluation import pitcher_dist as pd
    assert pd.rows_for_age(r, 18) == r.joint_age[18] != r.joint["17-19"]


def test_the_prior_age_entry_is_used_for_its_age_only() -> None:
    prior = _prior()
    band = {"growth": (0.20,) * 128, "revision": (-0.05,) * 128}
    prior["marginals"] = {t: {"17-19": band, "19": {"growth": (0.40,) * 128, "revision": (-0.05,) * 128}}
                          for t in ("stuff", "movement", "hra", "control")}
    r = _read(None, "movement", prior)
    assert r.age_source[19] == "age" and r.age_source[18] == "band"
    assert sum(x[0] for x in r.joint_age[19]) / 128 == pytest.approx(0.40, abs=1e-3)
    assert sum(x[0] for x in r.joint_age[18]) / 128 == pytest.approx(0.20, abs=1e-3)


def test_the_shipped_prior_has_per_age_marginals() -> None:
    m = PITCHER_TOOL_PRIOR["marginals"]["stuff"]
    for a in range(17, 27):
        node = m[str(a)]
        assert len(node["growth"]) == len(node["revision"]) == 128 and node["n_age_seasons"] >= 1
    assert "17" in PITCHER_TOOL_PRIOR["leave_one_out"]["vMLB"]["marginals"]["stuff"]


# ---------------------------------------------------------------------------
# cached mapped rows (pitcher evaluation step 5)
# ---------------------------------------------------------------------------

def test_the_cached_rows_rebuild_the_same_path_tables() -> None:
    import json
    from statsplusplus.evaluation import development_tools as dt
    from statsplusplus.evaluation import pitcher_dist as pd
    r = _read(_raw(("stuff", "movement", "control"), [{"start": "x", "end": "y"}]), "movement")
    cache = json.loads(json.dumps(dt.rows_cache(r, "fp")))           # through JSON, as stored
    back = dt.rates_from_cache(cache)
    assert back.joint == r.joint and back.joint_age == r.joint_age
    a, b = pd.path_tables(r), pd.path_tables(back)
    assert all(a[k].progress == b[k].progress for k in a)


def test_fingerprint_moves_with_any_input() -> None:
    from statsplusplus.evaluation.development_tools import rows_fingerprint
    node, prior, params = {"status": "learned"}, {"version": 1}, {"s0": 2.0}
    base = rows_fingerprint(node, prior, "hra", params)
    assert base == rows_fingerprint({"status": "learned"}, {"version": 1}, "hra", {"s0": 2.0})
    assert len({base, rows_fingerprint({"status": "x"}, prior, "hra", params), rows_fingerprint(node, {"version": 2}, "hra", params),
                rows_fingerprint(node, prior, "movement", params), rows_fingerprint(node, prior, "hra", {"s0": 3.0})}) == 5


def test_path_tables_read_a_matching_cache_and_ignore_a_stale_one() -> None:
    from statsplusplus.evaluation import development_tools as dt
    raw = _raw(("stuff", "movement", "control"), [{"start": "x", "end": "y"}])
    ctx = SimpleNamespace(development_rates=raw, tool_weights={"pitcher_run_space": {"movement_tool": "movement"}})
    from statsplusplus.evaluation import service
    live = service.pitcher_path_tables(ctx)
    good = dict(raw, pitcher_rows=service.pitcher_rows_cache(ctx))
    ctx_good = SimpleNamespace(development_rates=good, tool_weights=ctx.tool_weights)
    assert all(service.pitcher_path_tables(ctx_good)[k].progress == live[k].progress for k in live)
    # a stale cache (rows from other rates) is ignored: the tables are built from the stored rates
    stale = dict(good, pitcher_rows=dict(good["pitcher_rows"], fingerprint="old",
                                         joint_age={a: [[0.9] * 6 for _ in rows] for a, rows in good["pitcher_rows"]["joint_age"].items()}))
    ctx_stale = SimpleNamespace(development_rates=stale, tool_weights=ctx.tool_weights)
    assert all(service.pitcher_path_tables(ctx_stale)[k].progress == live[k].progress for k in live)
    assert dt.rates_from_cache(stale["pitcher_rows"]).joint_age != dt.rates_from_cache(good["pitcher_rows"]).joint_age
