"""Checkpoint scorecard, build step: run one engine on copies of the as-of frozen leagues. Research only.

Run it from an engine's own code root with that root's ``src`` first on PYTHONPATH (it works for the old engine, the
``main`` archive, and for the new one; it touches no API that exists only on the branch):

    cd <root> && PYTHONPATH=<root>/src python3 <root>/scripts/research/scorecard_build.py \
        --asof data/baselines/asof/frozen --data <root>/data [--leagues vmlb emlb ppl]

For each league it copies ``<asof>/<league>`` (sqlite online backup + config; the frozen source is only read) to
``<data>/<league>``, pins every ``get_league_dir`` to that copy, and runs this root's calibrate -> evaluation engine ->
fv_calc. The old engine does not store a per-year WAR path, so ``compute_player_value`` is wrapped to record the first
three projected years' WAR per player (``<data>/<league>/year1_war.json``); the new engine's stored value path holds the same.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import shutil
import sqlite3
import sys
from pathlib import Path


def _copy(src: Path, dst: Path) -> None:
    (dst / "config").mkdir(parents=True, exist_ok=True)
    for f in (src / "config").iterdir():
        if f.is_file():
            shutil.copy2(f, dst / "config" / f.name)
    s = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    d = sqlite3.connect(dst / "league.db")
    s.backup(d)
    d.close()
    s.close()


LOO_NAME = {"vmlb": "vMLB", "ppl": "PPL"}   # source leagues of the development prior (new engine only)


def _leave_one_out(name: str) -> object:
    """Overwrite the full development priors, in place, with the leave-one-out priors of source league ``name``.

    An as-of copy has no learned seasons, so the engine falls back to the FULL prior, which was built from the very
    seasons the scorecard scores against. A source league normally learns against the prior built without its own
    seasons; this gives the as-of copy that prior, so its predictions are out of sample. Returns the saved originals.
    """
    import copy
    from statsplusplus.evaluation.constants import DEVELOPMENT_PRIOR as P
    from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR as T
    saved = (copy.deepcopy(P), copy.deepcopy(T))
    for kind in ("hitters", "pitchers"):
        P[kind]["ages"] = P["leave_one_out"][name][kind]["ages"]
    for tool, node in T["tools"].items():
        node["ages"] = T["leave_one_out"][name]["tools"][tool]["ages"]
    T["marginals"] = T["leave_one_out"][name]["marginals"]
    T["joint"] = T["leave_one_out"][name]["joint"]
    return saved


def _restore(saved: object) -> None:
    from statsplusplus.evaluation.constants import DEVELOPMENT_PRIOR as P
    from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR as T
    sp, st_ = saved  # type: ignore[misc]
    P.clear(); P.update(sp)
    T.clear(); T.update(st_)


def _run(league_dir: Path, root: Path) -> None:
    import statsplusplus
    import statsplusplus.config.league_context as lc
    from statsplusplus.data import calibrate, evaluation_engine, fv_calc
    pkg = Path(statsplusplus.__file__).resolve()
    if root.resolve() not in pkg.parents:
        raise RuntimeError(f"statsplusplus resolves outside the root: {pkg}")
    orig = lc.get_league_dir
    pinned = lambda slug=None: league_dir  # noqa: E731
    mods = [m for n, m in list(sys.modules.items())
            if n.startswith("statsplusplus") and getattr(m, "get_league_dir", None) is orig]
    for m in mods:
        m.get_league_dir = pinned
    calibrate._cfg_cache = None
    year1: dict[int, list[float]] = {}
    import statsplusplus.evaluation.player_value as pv
    real = pv.compute_player_value

    def wrapped(*a, **k):   # type: ignore[no-untyped-def]
        res = real(*a, **k)
        pid = sys._getframe(1).f_locals.get("pid")
        if pid is not None and "years_control" in k:
            # the first three projected years' WAR, past the contract too (WAR does not depend on the salary path)
            wide = real(**{**k, "years_control": max(int(k["years_control"]), 3), "salaries": None})
            year1[int(pid)] = [float(r["war"]) for r in wide.get("breakdown", [])[:3]]
        return res
    pv.compute_player_value = wrapped
    saved = None
    if league_dir.name in LOO_NAME:
        try:
            saved = _leave_one_out(LOO_NAME[league_dir.name])
            print(f"{league_dir.name}: development prior replaced by its leave-one-out prior")
        except (ImportError, KeyError):
            saved = None     # the old engine has no development prior
    try:
        if lc.get_league_dir().resolve() != league_dir.resolve():
            raise RuntimeError("league pin failed")
        buf = io.StringIO()
        from statsplusplus.data.db import init_schema
        init_schema(league_dir)     # refresh does this first: the mlb_* views are the current code's before calibrate reads them
        with contextlib.redirect_stdout(buf):
            calibrate.calibrate()
            evaluation_engine.run(league_dir=league_dir)
            fv_calc.run(league_dir)
        (league_dir / "pipeline.log").write_text(buf.getvalue())
    finally:
        if saved is not None:
            _restore(saved)
        pv.compute_player_value = real
        for m in mods:
            m.get_league_dir = orig
        calibrate._cfg_cache = None
    (league_dir / "year1_war.json").write_text(json.dumps(year1))
    print(f"{league_dir.name}: done, {len(year1)} per-year WAR lists captured via compute_player_value")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--asof", type=Path, required=True)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--leagues", nargs="+", default=["vmlb", "emlb", "ppl"])
    ap.add_argument("--root", type=Path, default=Path.cwd())
    a = ap.parse_args()
    import statsplusplus
    print("engine:", statsplusplus.__file__)
    for lg in a.leagues:
        dst = a.data / lg
        if dst.exists():
            shutil.rmtree(dst)
        _copy(a.asof / lg, dst)
        _run(dst, a.root)


if __name__ == "__main__":
    main()
