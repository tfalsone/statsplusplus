"""Outcome-distribution validation report (written each refresh, never fits anything).

The outcome prior (``OUTCOME_PRIOR``) is provisional: development rates cannot be
identified from the ratings history stored so far (design outcome-distribution
§9.8). This report compares the new distribution against three independent
signals so a drift or a bad prior is visible, but nothing here feeds back into
any model, grade or surplus value.

Sections of ``config/outcome_validation.json``:
  * ``flow``        slot-based regular inflow per year (MLB hitters at or above the
                    median-regular tool grade / mean seasons as an everyday regular)
                    vs expected regulars per birth cohort from the distribution.
  * ``tiers``       per-FV-tier mean star / regular / bust odds vs the FanGraphs
                    hitter reference (external sanity check, not a fit target).
  * ``transitions`` ratings_history growth of current tools and erosion of
                    potential tools per age band, with league-wide re-grade
                    snapshot pairs excluded.

Run via :func:`run`, which logs and swallows every error (a report failure must
never fail a refresh).
"""

from __future__ import annotations

import json
import logging
import sqlite3
import statistics as st
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Optional

from statsplusplus.config.ratings import norm_continuous
from statsplusplus.data import development_rates
from statsplusplus.config.evaluation_context import (
    DEVELOPMENT_RATES, load_evaluation_context, save_development_rates)
from statsplusplus.evaluation.constants import REGRADE_MEDIAN_SHIFT
from statsplusplus.evaluation.development import resolve_regime
from statsplusplus.models.evaluation import EvaluationContext
from statsplusplus.evaluation.outcome_dist import hitter_outcome

logger = logging.getLogger(__name__)

REPORT_NAME = "outcome_validation.json"

# FanGraphs (Clemens, July 2026) hitter references: FV -> (expected surplus $M,
# star odds). Star = 2+ seasons of 4+ WAR in team control, so it is NOT the same
# event as P(peak >= FV-60 WAR); the comparison is directional only.
FG_HITTER: dict[int, tuple[float, float]] = {
    70: (195.0, .875), 65: (95.0, .40), 60: (82.0, .33), 55: (55.0, .175),
    50: (45.0, .135), 45: (14.5, .035), 40: (5.5, .008),
}
TIERS = [70, 65, 60, 55, 50, 45, 40, 35]

MIN_RUN_DAYS = 180
GAP_MIN_WOBA = 0.04
AGE_BANDS: list[tuple[str, int, int]] = [
    ("<=19", 0, 19), ("20-21", 20, 21), ("22-23", 22, 23), ("24-26", 24, 26), ("27+", 27, 99),
]
_PITCHER_ROLES = (11, 12, 13)


# ---------------------------------------------------------------------------
# Flow
# ---------------------------------------------------------------------------

def median_regular_grade(conn: sqlite3.Connection) -> float:
    """Median tool grade of last season's everyday (400+ PA) MLB hitters."""
    yr = conn.execute("""SELECT year FROM mlb_batting_stats WHERE split_id=1 GROUP BY year
                         HAVING SUM(pa>=400)>=60 ORDER BY year DESC LIMIT 1""").fetchone()
    if not yr:
        return 50
    v = sorted(r[0] for r in conn.execute("""SELECT r.tool_only_score FROM latest_ratings r
        JOIN (SELECT player_id, SUM(pa) pa FROM mlb_batting_stats WHERE split_id=1 AND year=? GROUP BY player_id) b
        USING(player_id) JOIN players p USING(player_id)
        WHERE p.role NOT IN (11,12,13) AND b.pa>=400 AND r.tool_only_score IS NOT NULL""", (yr[0],)))
    return v[len(v) // 2] if v else 50


def regular_tenure(conn: sqlite3.Connection) -> float:
    """Mean seasons of 400+ PA for hitters whose first stored season is not the
    first season on record (so careers started before the data are excluded)."""
    first = conn.execute("SELECT MIN(year) FROM mlb_batting_stats").fetchone()[0]
    if first is None:
        return 0.0
    ten = [r[0] for r in conn.execute("""SELECT COUNT(*) FROM (SELECT player_id, year, SUM(pa) pa
        FROM mlb_batting_stats WHERE split_id=1 GROUP BY player_id, year) WHERE pa>=400
        GROUP BY player_id HAVING MIN(year) BETWEEN ? AND ?""", (first + 1, first + 8))]
    return float(sum(ten) / len(ten)) if ten else 0.0


def slot_inflow(conn: sqlite3.Connection) -> dict[str, Any]:
    """Regulars the league must mint per year to keep its MLB hitter slots filled."""
    cut = median_regular_grade(conn)
    n_grade = conn.execute("""SELECT COUNT(*) FROM player_evaluation pe JOIN latest_ratings r USING(player_id)
        WHERE pe.level='MLB' AND pe.bucket NOT IN ('SP','RP') AND r.tool_only_score>=?""", (cut,)).fetchone()[0]
    tenure = regular_tenure(conn)
    return {
        "slot_inflow_per_year": round(n_grade / tenure, 1) if tenure else None,
        "median_regular_grade": cut,
        "regular_tenure_seasons": round(tenure, 2),
        "mlb_hitters_at_or_above_grade": n_grade,
    }


# ---------------------------------------------------------------------------
# Distribution-based sections
# ---------------------------------------------------------------------------

def _load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _hitter_prospect_dists(conn: sqlite3.Connection, ctx: EvaluationContext) -> Optional[list[dict[str, Any]]]:
    """Distribution for every graded hitter prospect, or None without run-space calibration."""
    run_space = ctx.run_space or {}
    mapping, anchor = run_space.get("comp_mapping"), run_space.get("anchor")
    if not mapping or not anchor:
        return None
    from statsplusplus.evaluation.service import hitter_path_tables
    paths = hitter_path_tables(ctx)
    params = ctx.weights.outcome_prior
    rows = conn.execute("""
        SELECT pe.player_id, pe.age, pe.level, pe.bucket, pe.fv, pe.stat_confidence,
               r.tool_only_score, r.true_ceiling
        FROM player_evaluation pe
        JOIN prospect_fv pf USING(player_id)
        JOIN latest_ratings r USING(player_id)
        WHERE pe.fv IS NOT NULL AND pe.fv > 0 AND pe.bucket NOT IN ('SP','RP')
          AND pe.age IS NOT NULL AND pe.level IS NOT NULL
          AND r.tool_only_score IS NOT NULL AND r.true_ceiling IS NOT NULL""").fetchall()
    out: list[dict[str, Any]] = []
    for pid, age, level, bucket, fv, sc, floor, ceil in rows:
        d = hitter_outcome(float(floor), float(ceil), float(age), str(bucket), paths, params, mapping, anchor)
        out.append({"player_id": pid, "age": age, "fv": int(fv), "dist": d})
    return out


def cohort_and_tiers(conn: sqlite3.Connection, ctx: EvaluationContext) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    """Expected regulars per birth cohort and per-FV-tier odds vs FanGraphs."""
    ps = _hitter_prospect_dists(conn, ctx)
    if ps is None:
        return None, None
    coh = [p for p in ps if 18 <= p["age"] <= 21]
    cohort = {
        "expected_regulars_per_cohort_18_21": round(sum(p["dist"].regular_prob for p in coh) / 4, 1),
        "n_prospects_18_21": len(coh),
    }
    by_fv: dict[int, list[Any]] = defaultdict(list)
    for p in ps:
        by_fv[p["fv"]].append(p["dist"])
    tiers: dict[str, Any] = {}
    for t in TIERS:
        ds = by_fv.get(t)
        if not ds:
            continue
        fg = FG_HITTER.get(t)
        tiers[str(t)] = {
            "n": len(ds),
            "mean_star_prob": round(st.mean(d.star_prob for d in ds), 4),
            "mean_regular_prob": round(st.mean(d.regular_prob for d in ds), 4),
            "mean_bust_prob": round(st.mean(d.bust_prob for d in ds), 4),
            "mean_war": round(st.mean(d.mean_war for d in ds), 3),
            "fangraphs_star_odds": fg[1] if fg else None,
        }
    return cohort, tiers


# ---------------------------------------------------------------------------
# ratings_history transitions
# ---------------------------------------------------------------------------

_Ratings = tuple[tuple[float, ...], tuple[float, ...]]   # (current x4, potential x4), 20-80


def _load_snapshots(conn: sqlite3.Connection, scale: str) -> dict[str, dict[int, _Ratings]]:
    snaps: dict[str, dict[int, _Ratings]] = defaultdict(dict)
    for row in conn.execute("""
        SELECT h.snapshot_date, h.player_id, h.cntct, h.gap, h.pow, h.eye,
               h.pot_cntct, h.pot_gap, h.pot_pow, h.pot_eye
        FROM ratings_history h JOIN players p USING(player_id)
        WHERE p.role NOT IN (11,12,13)"""):
        v = [norm_continuous(x, scale) for x in row[2:]]
        if any(x is None for x in v):
            continue
        f = [float(x) for x in v if x is not None]
        snaps[row[0]][row[1]] = (tuple(f[:4]), tuple(f[4:]))
    return snaps


def _pair_shift(a: dict[int, _Ratings], b: dict[int, _Ratings]) -> float:
    """Largest |median change| (mean over four tools) of current or potential tools."""
    dc: list[float] = []
    dp: list[float] = []
    for pid, (c1, p1) in b.items():
        prev = a.get(pid)
        if prev:
            dc.append(sum(c1) / 4 - sum(prev[0]) / 4)
            dp.append(sum(p1) / 4 - sum(prev[1]) / 4)
    if not dc:
        return 0.0
    return max(abs(st.median(dc)), abs(st.median(dp)))


def transitions(conn: sqlite3.Connection, ctx: EvaluationContext) -> Optional[dict[str, Any]]:
    """Per-age-band development stats from clean (no re-grade) ratings_history runs."""
    league_dir = ctx.league_dir
    fit = (ctx.run_space or {}).get("tool_woba_fit")
    if not fit or len(fit) != 5:
        return None
    scale = ctx.ratings_scale
    snaps = _load_snapshots(conn, scale)
    dates = sorted(snaps)
    if len(dates) < 2:
        return None

    def woba(t: tuple[float, ...]) -> float:
        return float(fit[0] + sum(a * b for a, b in zip(fit[1:], t)))

    excluded: list[list[str]] = []
    runs: list[list[str]] = [[dates[0]]]
    for d0, d1 in zip(dates, dates[1:]):
        if _pair_shift(snaps[d0], snaps[d1]) >= REGRADE_MEDIAN_SHIFT:
            excluded.append([d0, d1])
            runs.append([d1])
        else:
            runs[-1].append(d1)

    state = _load_json(league_dir / "config" / "state.json")
    now = date.fromisoformat(state.get("game_date") or dates[-1])
    ages = {r[0]: r[1] for r in conn.execute("SELECT player_id, age FROM players WHERE age IS NOT NULL")}
    obs: dict[str, dict[str, list[float]]] = {b[0]: {"cur": [], "pot": [], "closed": [], "eroded": []}
                                              for b in AGE_BANDS}
    used_runs = 0
    for run in runs:
        start, end = date.fromisoformat(run[0]), date.fromisoformat(run[-1])
        if (end - start).days < MIN_RUN_DAYS:
            continue
        used_runs += 1
        yrs = (end - start).days / 365.25
        back = (now - start).days / 365.25
        a, b = snaps[run[0]], snaps[run[-1]]
        for pid, (c1, p1) in b.items():
            prev, age = a.get(pid), ages.get(pid)
            if prev is None or age is None:
                continue
            c0, p0 = woba(prev[0]), woba(prev[1])
            c1w, p1w = woba(c1), woba(p1)
            band = next((n for n, lo, hi in AGE_BANDS if lo <= age - back <= hi), None)
            if band is None:
                continue
            o = obs[band]
            o["cur"].append((c1w - c0) / yrs)
            o["pot"].append((p1w - p0) / yrs)
            gap = p0 - c0
            if gap >= GAP_MIN_WOBA:
                o["closed"].append((c1w - c0) / gap / yrs)
                o["eroded"].append((p0 - p1w) / gap / yrs)

    def med(x: list[float]) -> Optional[float]:
        return round(st.median(x), 4) if x else None

    bands = {n: {"n": len(o["cur"]), "median_current_woba_change_per_year": med(o["cur"]),
                 "median_potential_woba_change_per_year": med(o["pot"]),
                 "n_with_gap": len(o["closed"]),
                 "median_gap_closed_from_below_per_year": med(o["closed"]),
                 "median_gap_eroded_from_above_per_year": med(o["eroded"])}
             for n, o in obs.items()}
    return {"snapshots": len(dates), "clean_runs_used": used_runs,
            "excluded_regrade_pairs": excluded, "age_bands": bands}


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def build_report(league_dir: Path) -> dict[str, Any]:
    """Compute the validation report for one league (read-only against the DB)."""
    conn = sqlite3.connect(f"file:{league_dir / 'league.db'}?mode=ro", uri=True)
    try:
        ctx = load_evaluation_context(league_dir)
        state = _load_json(league_dir / "config" / "state.json")
        cohort, tiers = cohort_and_tiers(conn, ctx)
        flow = slot_inflow(conn)
        if cohort:
            flow.update(cohort)
        return {
            "provisional_prior": True,
            "game_date": state.get("game_date"),
            "prior": ctx.weights.outcome_prior,
            "flow": flow,
            "tiers": tiers,
            "transitions": transitions(conn, ctx),
        }
    finally:
        conn.close()


def run(league_dir: Path, rates: bool = True) -> Optional[Path]:
    """Write ``config/outcome_validation.json`` (and, with ``rates``, ``config/development_rates.json``); log and continue
    on any failure. The refresh measures the rates before ``fv_calc`` (``write_development_rates``) and calls this with
    ``rates=False`` after it."""
    try:
        report = build_report(league_dir)
        path = league_dir / "config" / REPORT_NAME
        path.write_text(json.dumps(report, indent=2))
        logger.info("outcome validation report written: %s", path)
        if rates:
            write_development_rates(league_dir)
        return path
    except Exception as e:  # noqa: BLE001 - a report failure must never fail a refresh
        logger.warning("outcome validation report failed (ignored): %s", e)
        return None


DEVELOPMENT_RATES_NAME = DEVELOPMENT_RATES


def _ensure_pitcher_rows(league_dir: Path, ctx: Any, raw: dict[str, Any]) -> Path:
    """Store the league's mapped pitcher rows (``pitcher_rows``) in ``development_rates.json`` when they are missing or
    stale, so ``fv_calc`` reads them instead of mapping them (pitcher evaluation step 5). ``raw`` is the stored file."""
    from dataclasses import replace
    from statsplusplus.evaluation.service import pitcher_rows_cache, pitcher_rows_fingerprint
    path = league_dir / "config" / DEVELOPMENT_RATES_NAME
    ctx = replace(ctx, development_rates=raw)
    cache = raw.get("pitcher_rows")
    if isinstance(cache, dict) and cache.get("fingerprint") == pitcher_rows_fingerprint(ctx):
        return path
    raw["pitcher_rows"] = pitcher_rows_cache(ctx)
    path = save_development_rates(league_dir, raw)
    logger.info("pitcher development rows cached: %s", path)
    return path


def _ensure_hitter_rows(league_dir: Path, ctx: Any, conn: sqlite3.Connection, raw: dict[str, Any]) -> Path:
    """Store the hitters' measured per-year rows (``development_rates.hitter_rows`` over the stored hitter cycles) when the
    learned hitter node has none (a file measured before the rows existed), so the league's own rows blend in at once
    instead of after its next whole cycle. ``raw`` is the stored file."""
    from dataclasses import asdict
    path = league_dir / "config" / DEVELOPMENT_RATES_NAME
    node = raw.get("hitters") or {}
    fit = (ctx.run_space or {}).get("tool_woba_fit")
    if node.get("status") != "learned" or (node.get("tools") or {}).get("bat") or not (isinstance(fit, list) and len(fit) == 5):
        return path
    cycles = [(c["start"], c["end"]) for c in node.get("cycles") or []]
    pairs = development_rates.league_switch_pairs(conn, scale=ctx.ratings_scale, woba_fit=fit)
    tools, joint = development_rates.hitter_rows(conn, scale=ctx.ratings_scale, woba_fit=fit, cycles=cycles,
                                                 switch_pairs=pairs)
    node["tools"] = {k: asdict(v) for k, v in tools.items()}
    node["joint"] = [asdict(j) for j in joint]
    raw["hitters"] = node
    path = save_development_rates(league_dir, raw)
    logger.info("hitter development rows stored: %s", path)
    return path


def _ensure_hitter_tools(league_dir: Path, ctx: Any, conn: sqlite3.Connection, raw: dict[str, Any]) -> Path:
    """Store the hitters' bat-tool split (``hitters.hitter_tools``, finalization §6z7; display only) when the learned
    hitter node has none (a file measured before the split existed). Only that key is added, so the measured rates and
    the caches the grading reads (``pitcher_rows``, ``gap_revision``) keep their fingerprints. ``raw`` is the stored file."""
    from statsplusplus.data.hitter_tool_development import measure_hitter_tools
    path = league_dir / "config" / DEVELOPMENT_RATES_NAME
    node = raw.get("hitters") or {}
    if node.get("status") != "learned" or "hitter_tools" in node:
        return path
    cycles = [(c["start"], c["end"]) for c in node.get("cycles") or []]
    node["hitter_tools"] = measure_hitter_tools(
        conn, scale=ctx.ratings_scale, cycles=cycles,
        seasons=[development_rates.cycle_season(conn, *c) for c in cycles], rates_raw={"hitters": node})
    raw["hitters"] = node
    path = save_development_rates(league_dir, raw)
    logger.info("hitter tool split stored: %s", path)
    return path


def _ensure_pitcher_tools(league_dir: Path, ctx: Any, conn: sqlite3.Connection, raw: dict[str, Any]) -> Path:
    """Store the pitchers' tool split (``pitchers.pitcher_tools``, finalization §7f; display only) when the learned pitcher
    node has none (a file measured before the split existed, or just re-measured). Only that key is added, so the measured
    rates and the caches the grading reads keep their fingerprints (``rows_fingerprint`` ignores the key). Needs the cached
    pitcher rows, so it runs after ``_ensure_pitcher_rows``. ``raw`` is the stored file."""
    from dataclasses import replace
    from statsplusplus.data.pitcher_tool_development import measure_pitcher_tools
    from statsplusplus.evaluation.pitcher_dist import rows_by_age_of
    from statsplusplus.evaluation.service import _pitcher_movement_tool, pitcher_drawn_rates
    path = league_dir / "config" / DEVELOPMENT_RATES_NAME
    node = raw.get("pitchers") or {}
    if node.get("status") != "learned" or "pitcher_tools" in node:
        return path
    ctx = replace(ctx, development_rates=raw)
    cycles = [(c["start"], c["end"]) for c in node.get("cycles") or []]
    node["pitcher_tools"] = measure_pitcher_tools(
        conn, scale=ctx.ratings_scale, movement_tool=_pitcher_movement_tool(ctx), cycles=cycles,
        seasons=[development_rates.cycle_season(conn, *c) for c in cycles], rows=rows_by_age_of(pitcher_drawn_rates(ctx)))
    raw["pitchers"] = node
    path = save_development_rates(league_dir, raw)
    logger.info("pitcher tool split stored: %s", path)
    return path


def _try_pitcher_tools(league_dir: Path, ctx: Any, conn: sqlite3.Connection, path: Path) -> Path:
    """``_ensure_pitcher_tools`` last in the chain, on its own: a failure in this display-only split is logged and never
    skips the caches the grading reads."""
    try:
        return _ensure_pitcher_tools(league_dir, ctx, conn, json.loads(path.read_text()))
    except Exception as e:  # noqa: BLE001 - display only; the page then uses the common prior
        logger.warning("pitcher tool split failed (the page uses the common prior): %s", e, exc_info=True)
        return path


def ensure_development_caches(league_dir: Path) -> None:
    """Bring the stored development caches up to date for standalone ``calibrate`` runs.

    ``refresh.py`` passes ``--skip-dev-caches`` to ``calibrate.py`` and populates all caches
    once inside ``write_development_rates`` right before ``fv_calc`` (#43). Logs and ignores
    any failure (the grading then reads what is stored)."""
    try:
        ctx = load_evaluation_context(league_dir)
        if not ctx.development_rates:
            return
        conn = sqlite3.connect(f"file:{league_dir / 'league.db'}?mode=ro", uri=True)
        try:
            path = _ensure_pitcher_rows(league_dir, ctx, dict(ctx.development_rates))
            path = _ensure_hitter_rows(league_dir, ctx, conn, json.loads(path.read_text()))
            path = _ensure_hitter_tools(league_dir, ctx, conn, json.loads(path.read_text()))
            path = _ensure_gap_cells(league_dir, ctx, conn, json.loads(path.read_text()))
            _try_pitcher_tools(league_dir, ctx, conn, path)
        finally:
            conn.close()
    except Exception as e:  # noqa: BLE001 - never fail a refresh for a cache
        logger.warning("development caches failed (ignored): %s", e)


def _ensure_gap_cells(league_dir: Path, ctx: Any, conn: sqlite3.Connection, raw: dict[str, Any]) -> Path:
    """Store the league's gap cells (arm G, ``data.gap_cells``) in ``development_rates.json`` when they are missing or
    stale, so ``fv_calc`` draws growth and revision by age band x gap tercile. ``raw`` is the stored file."""
    from statsplusplus.data import gap_cells
    path = league_dir / "config" / DEVELOPMENT_RATES_NAME
    fit = (ctx.run_space or {}).get("tool_woba_fit")
    if gap_cells.cells_current(raw, scale=ctx.ratings_scale, woba_fit=fit, tool_weights=ctx.tool_weights):
        return path
    raw["gap_revision"] = gap_cells.gap_cells(conn, raw, scale=ctx.ratings_scale, woba_fit=fit,
                                              tool_weights=ctx.tool_weights)
    path = save_development_rates(league_dir, raw)
    logger.info("development gap cells stored: %s", path)
    return path


def write_development_rates(league_dir: Path) -> Optional[Path]:
    """Update ``config/development_rates.json`` once per completed season (not on every refresh).

    Measures the league's own development rates from ``ratings_history`` (``data/development_rates.py``)
    when a new whole cycle exists, the rates version or common prior changed, or the experimental
    development settings changed (which restarts the learned history). Otherwise the stored file stays
    as it is. Logs and returns None on any failure.
    """
    try:
        ctx = load_evaluation_context(league_dir)
        fit = (ctx.run_space or {}).get("tool_woba_fit")
        state = _load_json(league_dir / "config" / "state.json")
        game_date = state.get("game_date")
        regime = resolve_regime((ctx.development_rates or {}).get("regime"), ctx.experimental_development, game_date)
        conn = sqlite3.connect(f"file:{league_dir / 'league.db'}?mode=ro", uri=True)
        try:
            if development_rates.is_current(conn, ctx.development_rates, regime):
                logger.info("development rates current (no new whole cycle): kept")
                path = _ensure_pitcher_rows(league_dir, ctx, dict(ctx.development_rates or {}))
                path = _ensure_hitter_rows(league_dir, ctx, conn, json.loads(path.read_text()))
                path = _ensure_hitter_tools(league_dir, ctx, conn, json.loads(path.read_text()))
                path = _ensure_gap_cells(league_dir, ctx, conn, json.loads(path.read_text()))
                return _try_pitcher_tools(league_dir, ctx, conn, path)
            from statsplusplus.data.pitcher_perf_data import levels_of
            from statsplusplus.evaluation.service import pitcher_run_space
            rates = development_rates.measure_league(
                conn, scale=ctx.ratings_scale,
                woba_fit=fit if isinstance(fit, list) and len(fit) == 5 else None,
                game_date=game_date, regime=regime, pitcher_space=pitcher_run_space(ctx),
                milb_levels=levels_of(_load_json(league_dir / "config" / "league_settings.json")))
            raw = development_rates.to_json(rates)
            path = save_development_rates(league_dir, raw)
            logger.info("development rates written: %s", path)
            path = _ensure_pitcher_rows(league_dir, ctx, json.loads(path.read_text()))
            path = _ensure_hitter_rows(league_dir, ctx, conn, json.loads(path.read_text()))
            path = _ensure_hitter_tools(league_dir, ctx, conn, json.loads(path.read_text()))
            path = _ensure_gap_cells(league_dir, ctx, conn, json.loads(path.read_text()))
            return _try_pitcher_tools(league_dir, ctx, conn, path)
        finally:
            conn.close()
    except Exception as e:  # noqa: BLE001 - never fail a refresh for a report-only file
        logger.error("development rates failed (the grading reads the stored file or the prior): %s", e, exc_info=True)
        return None
