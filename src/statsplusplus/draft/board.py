"""Draft board core: load the uploaded pool, score prospects, build pick lists, simulate a draft.

Moved from ``scripts/draft_board.py`` (Phase R step R7); the CLI there keeps only argument parsing
and printing. Every entry point takes the league directory explicitly (no active-league fallback),
so the web layer always builds the board from the request's league.
"""
from __future__ import annotations

import json
import math
import random
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Optional

from statsplusplus.config.league_config import LeagueConfig
from statsplusplus.data.db import primary_league_predicate
from statsplusplus.data.evaluation_store import prospect_rank_order, prospect_rank_score

Row = Any   # sqlite3.Row or a dict with the board columns


# ═══════════════════════════════════════════════════════════════════════════
# Data Layer — loading and querying
# ═══════════════════════════════════════════════════════════════════════════

_BOARD_SQL = """
    SELECT pf.fv, pf.fv_continuous, pf.peak_war, pf.fv_str, pf.bucket, pf.prospect_surplus, pf.bust_pct, pf.fv_if_works,
           p.name, p.age, p.player_id,
           r.composite_score, r.true_ceiling, r.offensive_grade,
           r.pot_cntct, r.pot_gap, r.pot_pow, r.pot_eye,
           r.cntct, r.gap, r.pow, r.eye, r.speed,
           r.pot_stf, r.pot_mov, r.pot_ctrl,
           r.stf, r.mov, r.ctrl,
           r.ofr, r.ifr, r.c_frm, r.acc, r.pot,
           r.fst, r.snk, r.crv, r.sld, r.chg, r.splt, r.cutt, r.cir_chg, r.scr, r.frk, r.kncrv, r.knbl,
           r.pot_fst, r.pot_snk, r.pot_crv, r.pot_sld, r.pot_chg, r.pot_splt, r.pot_cutt, r.pot_cir_chg, r.pot_scr, r.pot_frk, r.pot_kncrv, r.pot_knbl,
           r.stm, p.level, r.wrk_ethic, r.int_, r.lead
    FROM prospect_fv pf
    JOIN players p ON pf.player_id = p.player_id
    JOIN latest_ratings r ON r.player_id = p.player_id
    WHERE pf.player_id IN ({placeholders})
    ORDER BY __RANK__, pf.prospect_surplus DESC
""".replace("__RANK__", prospect_rank_order("pf"))


def _connect(league_dir: Path) -> sqlite3.Connection:
    db = league_dir / "league.db"
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    return conn


def _get_num_teams(league_dir: Path) -> int:
    try:
        cfg = LeagueConfig(base_dir=league_dir)
        return len(cfg.mlb_team_ids)
    except Exception:
        return 30


def parse_draft_pool_rows(raw: Any) -> tuple[list[int], dict[int, str]]:
    """Parse ``/draftpool/`` CSV rows into ``(player_ids, bonus_demands_by_pid)``.

    Tolerates header variations (``ID``/``id``/``player_id``,
    ``Demand``/``demand``/``Bonus Demand``). Deduplicates IDs while preserving
    row order.
    """
    pids: list[int] = []
    demands: dict[int, str] = {}
    seen: set[int] = set()
    for row in raw or []:
        if not isinstance(row, dict):
            continue
        low = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
        raw_id = low.get("id")
        if raw_id in (None, ""):
            raw_id = low.get("player_id")
        if raw_id in (None, ""):
            raw_id = low.get("pid")
        try:
            pid = int(str(raw_id).strip())
        except (TypeError, ValueError):
            continue
        if pid in seen:
            continue
        seen.add(pid)
        pids.append(pid)
        demand = (
            low.get("demand")
            or low.get("bonus_demand")
            or low.get("bonus demand")
            or low.get("signing_demand")
            or ""
        )
        demand_str = str(demand).strip() if demand is not None else ""
        if demand_str:
            demands[pid] = demand_str
    return pids, demands


def _fetch_live_pool_ids(league_dir: Path) -> list[int]:
    """Fetch undrafted player IDs from StatsPlus ``/draftpool/`` for ``league_dir``.

    Returns an empty list when credentials are absent for ``league_dir`` or the
    API request fails, so callers never leak another league's credentials.
    """
    try:
        from statsplusplus.client import statsplus as _dc
        from statsplusplus.config.league_context import get_statsplus_token

        cfg = LeagueConfig(base_dir=league_dir)
        slug = str(cfg.settings.get("statsplus_slug") or "")
        token = get_statsplus_token(league_dir)
        if not (slug and token):
            return []
        _dc.configure(slug, token)
        raw = _dc.get_draft_pool()
        pids, _ = parse_draft_pool_rows(raw)
        return pids
    except Exception:
        return []


def _load_pool_ids(league_dir: Path) -> list[int]:
    pool_path = league_dir / "config" / "draft_pool.json"
    if not pool_path.exists():
        raise FileNotFoundError("No draft pool uploaded. Upload via the web UI first.")
    ids: list[int] = json.loads(pool_path.read_text())["player_ids"]
    return ids


class StalePoolError(Exception):
    """The uploaded draft pool is from a prior draft (players already drafted)."""


# Amateur (draft-eligible) DB levels. A fresh pool is predominantly these; a
# prior draft's pool has mostly moved into org levels.
_AMATEUR_LEVELS = {"0", "10", "11"}
_POOL_FRESH_MIN_AMATEUR_FRAC = 0.5


def pool_staleness_report(conn: Any, pool_ids: list[int]) -> dict[str, Any]:
    """Diagnostic for the stale-pool guard. Returns a dict describing how the
    uploaded pool resolves against the current DB, so a blocked draft request
    can log *why* it was flagged (resolved/amateur counts, fraction, levels).
    """
    if not pool_ids:
        return {"total": 0, "resolved": 0, "amateur": 0, "frac": None,
                "levels": {}, "stale": False, "reason": "empty pool"}
    sample = pool_ids if len(pool_ids) <= 300 else pool_ids[:300]
    ph = ",".join("?" * len(sample))
    rows = conn.execute(
        f"SELECT level FROM players WHERE player_id IN ({ph})", sample).fetchall()
    levels: dict[str, int] = {}
    for r in rows:
        lvl = str(r[0])
        levels[lvl] = levels.get(lvl, 0) + 1
    if not rows:
        return {"total": len(sample), "resolved": 0, "amateur": 0, "frac": None,
                "levels": {}, "stale": True, "reason": "none resolve in this DB"}
    amateur = sum(c for lvl, c in levels.items() if lvl in _AMATEUR_LEVELS)
    frac = amateur / len(rows)
    stale = frac < _POOL_FRESH_MIN_AMATEUR_FRAC
    return {"total": len(sample), "resolved": len(rows), "amateur": amateur,
            "frac": round(frac, 3), "levels": levels, "stale": stale,
            "reason": (f"amateur frac {frac:.2f} < {_POOL_FRESH_MIN_AMATEUR_FRAC}"
                       if stale else "fresh")}


def _pool_is_stale(conn: Any, pool_ids: list[int]) -> bool:
    """True if the uploaded pool looks like a *prior* draft's pool — most of its
    players are no longer on amateur levels (they've been drafted). Conservative:
    empty pool → not stale; only flags when clearly so.
    """
    return bool(pool_staleness_report(conn, pool_ids)["stale"])


def _query_board(conn: Any, pids: list[int]) -> list[Row]:
    ph = ",".join("?" * len(pids))
    sql = _BOARD_SQL.format(placeholders=ph)
    rows: list[Row] = conn.execute(sql, pids).fetchall()
    return rows


def load_board(league_dir: Path) -> tuple[list[Row], dict[int, dict[str, Any]], dict[str, int], int, sqlite3.Connection]:
    """Load full draft board with ADP and needs. Returns (rows, adp, needs, num_teams, conn).

    Uses ``config/draft_pool.json`` when present and fresh; otherwise falls back
    to live StatsPlus ``/draftpool/`` for ``league_dir`` (#53) before raising
    ``FileNotFoundError`` or ``StalePoolError``.

    league_dir: resolve all data (DB, pool, config) from this league directory.
    The web layer MUST pass its request-scoped league dir — the process-global
    active league (app_config.json) can differ from the browser's session league,
    which would build the board from the wrong league (cross-league name/ID leak).
    """
    conn = _connect(league_dir)
    try:
        stale_report: Optional[dict[str, Any]] = None
        missing_err: Optional[FileNotFoundError] = None
        pids: list[int] = []
        try:
            pids = _load_pool_ids(league_dir)
            report = pool_staleness_report(conn, pids)
            if report["stale"]:
                stale_report = report
                pids = []
        except FileNotFoundError as exc:
            missing_err = exc

        if not pids and (missing_err is not None or stale_report is not None):
            live_pids = _fetch_live_pool_ids(league_dir)
            if live_pids and not pool_staleness_report(conn, live_pids)["stale"]:
                pids = live_pids
            elif stale_report is not None:
                err: Any = StalePoolError(
                    "The uploaded draft pool is from a previous draft (its players have "
                    "already been drafted). Upload the current draft-eligible export via "
                    "'Upload Pool' to generate an accurate list.")
                err.report = stale_report  # diagnostic for the web layer to log
                raise err
            elif missing_err is not None:
                raise missing_err

        rows = _query_board(conn, pids)
        num_teams = _get_num_teams(league_dir)
        adp = compute_adp(rows, num_teams)
        needs = compute_org_needs(conn, league_dir)
        return rows, adp, needs, num_teams, conn
    except Exception:
        conn.close()
        raise


# ═══════════════════════════════════════════════════════════════════════════
# Valuation — scoring and ranking logic
# ═══════════════════════════════════════════════════════════════════════════

_PITCH_KEYS = ["fst", "snk", "crv", "sld", "chg", "splt", "cutt", "cir_chg", "scr", "frk", "kncrv", "knbl"]

# Normal age for a level — pitchers at or above this age should have developed their arsenal
# Level 0 = amateur/draft pool: use 21 as threshold (college juniors should have 3 pitches)
_LEVEL_NORM_AGE = {"0": 21, "1": 27, "2": 26, "3": 24, "4": 22, "5": 21, "6": 19, "7": 18, "8": 18}


def _arsenal_adjustment(r: Row) -> float:
    """Arsenal quality adjustment for SP. Returns bonus (positive) or penalty (negative).

    Evaluates two dimensions:
    1. Depth risk (thin arsenal penalty): age-adjusted, penalizes older pitchers
       who haven't developed their 3rd pitch.
    2. Elite arsenal bonus: rewards pitchers with 4+ plus pitches (pot >= 60)
       or exceptionally deep arsenals (3+ pitches currently developed).

    Returns a float in roughly [-2, +2] range.
    """
    age = r["age"] or 0
    try:
        level = str(r["level"] or "6")
    except (KeyError, IndexError):
        level = "6"
    norm_age = _LEVEL_NORM_AGE.get(level, 21)

    # Gather pitch data
    pitches = []
    for k in _PITCH_KEYS:
        cur = r[k] or 0 if k in r.keys() else 0
        pot = r[f"pot_{k}"] or 0 if f"pot_{k}" in r.keys() else 0
        if pot >= 30:
            pitches.append((cur, pot))

    pitches.sort(key=lambda x: -x[1])  # sort by potential descending

    pot_45 = sum(1 for _, p in pitches if p >= 45)
    pot_60 = sum(1 for _, p in pitches if p >= 60)
    cur_35 = sum(1 for c, _ in pitches if c >= 35)

    adjustment = 0.0

    # === PENALTY: Thin arsenal (age-adjusted) ===
    # Only applies at/above norm age with underdeveloped pitches
    if age >= norm_age and pot_45 >= 3 and cur_35 < 3:
        age_over = age - norm_age
        adjustment -= 1 + min(1, age_over * 0.5)  # -1 to -2

    # === BONUS: Elite arsenal depth ===
    if pot_60 >= 4:
        adjustment += 0.5  # Elite depth — 4+ plus pitches

    # Developed depth bonus: 3+ pitches already at 35+ current (for older pitchers)
    # This rewards pitchers who've PROVEN their arsenal, not just projected it
    if age >= norm_age and cur_35 >= 4:
        adjustment += 0.5  # Deep and developed

    return adjustment


def draft_value(r: Row, needs: Optional[dict[str, int]] = None, pick_round: Optional[int] = None,
                params: Optional[dict[str, float]] = None) -> float:
    """Compute draft value score for a prospect row.

    Components: FV + Acc=VL penalty + contact floor / arsenal + needs + personality. No reliever discount, no ceiling
    bonus and no SP control floor (finalization Phase 5: FV is ceiling-anchored and carries the distribution, and the
    pitcher spine prices control; upside preference belongs to the outcome-presentation risk-appetite toggle).

    Args:
        r: Prospect row (sqlite3.Row or dict with rating fields).
        needs: Dict of bucket -> bonus value from compute_org_needs().
        pick_round: Current draft round (1-indexed). Used for needs gating
                    when params is None (backwards compat).
        params: Optional mapped parameter dict from draft_settings.map_to_params().
                When None, uses original hardcoded values.
    """
    # The continuous FV, not the rounded grade: below the 35 grade many prospects share one rounded value.
    # The shared prospect ranking key as one number: the continuous FV, with the expected peak WAR as the tie-break (many
    # prospects share the floored 35 grade; ``data.evaluation_store.prospect_rank_score``).
    def _col(name: str) -> Any:
        try:
            return r[name]
        except (KeyError, IndexError):
            return None
    fvc = _col("fv_continuous")
    fv = prospect_rank_score(float(fvc) if fvc is not None else float(r["fv"] or 0), _col("peak_war"))
    val = fv

    # No reliever discount: on the absolute FV ladder a reliever's FV already carries the role (pitcher evaluation
    # step 4 removed the former -5 / -2 "tweener" block and its slider, which counted the role twice).

    # Development risk is inside every prospect's FV (the outcome distribution), so the board adds no risk-label
    # penalty of its own (Phase R step R7). Acc=L carries no penalty anywhere (finalization §5h: no measured effect on
    # development). Acc=VL keeps its board penalty.
    acc_scale = params["acc_scale"] if params else 1.0
    if (r["acc"] or "") == "VL":
        val -= 4 * acc_scale

    # Contact floor penalty: power-dependent hitters with contact ceiling < 50
    # AND eye ceiling < 70 (no plate discipline to compensate)
    contact_floor_scale = params.get("contact_floor_scale", 1.0) if params else 1.0
    if r["bucket"] not in ("SP", "RP") and (r["pot_cntct"] or 0) < 50 and (r["pot_pow"] or 0) >= 80 and (r["pot_eye"] or 0) < 70:
        val -= 2 * contact_floor_scale
    # Thin arsenal penalty: SP whose 3rd pitch is underdeveloped relative to age.
    # An 18yo with a raw 3rd pitch is normal; a 21+ yo with the same is a red flag.
    # Also rewards elite arsenal depth (4+ plus pitches).
    if r["bucket"] == "SP":
        arsenal_scale = params.get("arsenal_scale", 1.0) if params else 1.0
        val += _arsenal_adjustment(r) * arsenal_scale

    # Organizational need bonus, scaled by settings
    if params:
        # When params provided, need_scale controls magnitude (0 = BPA only)
        need_scale = params.get("need_scale", 1.0)
        if needs and need_scale > 0:
            val += needs.get(r["bucket"], 0) * need_scale
    else:
        # Legacy behavior: needs only apply in round 3+
        if needs and pick_round and pick_round >= 3:
            val += needs.get(r["bucket"], 0)

    # Personality: Work Ethic and Intelligence affect development probability
    personality_scale = params.get("personality_scale", 1.0) if params else 1.0
    we = r["wrk_ethic"] if "wrk_ethic" in r.keys() else "N"
    intel = r["int_"] if "int_" in r.keys() else "N"
    if we == "H":
        val += 0.5 * personality_scale
    elif we == "L":
        val -= 0.5 * personality_scale
    if intel == "H":
        val += 0.25 * personality_scale
    elif intel == "L":
        val -= 0.25 * personality_scale
    lead = r["lead"] if "lead" in r.keys() else "N"
    if lead == "H":
        val += 0.15 * personality_scale
    elif lead == "L":
        val -= 0.15 * personality_scale
    return val


def compute_adp(rows: list[Row], num_teams: int) -> dict[int, dict[str, Any]]:
    """Compute ADP: POT rank, expected round, and value gap label per player."""

    # Use POT for ranking (what other GMs see). When POT is unavailable
    # (e.g., leagues that don't surface OVR/POT), fall back to true_ceiling.
    # Apply RP discount in ceiling-based sort: other GMs also devalue relievers.
    has_pot = any(r["pot"] for r in rows[:20])
    if has_pot:
        ranked = sorted(rows, key=lambda r: (-(r["pot"] or 0), r["age"] or 99))
    else:
        def _adp_sort_key(r: Row) -> tuple[float, float]:
            ceil = r["true_ceiling"] or 0
            # RPs drop significantly in other GMs' rankings too
            if r["bucket"] == "RP":
                ceil -= 15
            return (-ceil, r["age"] or 99)
        ranked = sorted(rows, key=_adp_sort_key)
    pot_rank = {r["player_id"]: i + 1 for i, r in enumerate(ranked)}

    fv_ranked = sorted(rows, key=lambda r: draft_value(r), reverse=True)
    fv_rank = {r["player_id"]: i + 1 for i, r in enumerate(fv_ranked)}

    result: dict[int, dict[str, Any]] = {}
    for r in rows:
        pid = r["player_id"]
        pr = pot_rank[pid]
        fr = fv_rank[pid]
        exp_rd = (pr - 1) // num_teams + 1
        gap = pr - fr

        if gap >= num_teams:
            label = "Sleeper"
        elif gap >= num_teams // 2:
            label = "Value"
        elif gap <= -num_teams:
            label = "Reach"
        elif gap <= -(num_teams // 2):
            label = "Goes Early"
        else:
            label = ""

        result[pid] = {
            "pot_rank": pr, "fv_rank": fr,
            "exp_round": exp_rd, "gap": gap, "label": label,
        }
    return result


def compute_org_needs(conn: Any, league_dir: Path) -> dict[str, int]:
    """Positional need scores based on roster weakness + farm depth.

    For standard FA leagues: departure-based (players leaving with thin farm depth).
    For perpetual arb leagues: weakness-based (MLB starter below league median
    AND farm has no FV 50+ prospect to replace them).

    Returns bucket -> bonus (0, 1, or 2).
    """
    try:
        cfg = LeagueConfig(base_dir=league_dir)
        my_team = cfg.my_team_id
        is_perpetual = cfg.settings.get("perpetual_arb", False)
        primary_lid = cfg.primary_league_id
    except Exception:
        return {}

    if is_perpetual:
        return _compute_org_needs_weakness(conn, my_team, primary_lid)
    else:
        return _compute_org_needs_departures(conn, my_team, primary_lid)


def _compute_org_needs_departures(conn: Any, my_team: Any, primary_lid: Optional[int] = None) -> dict[str, int]:
    """FA leagues: positions losing contributors with thin farm depth.

    Queries are team/org-scoped (my_team), so no cross-league contamination is
    possible here — primary_lid is accepted for dispatch symmetry.
    """
    pos_map = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "COF", 8: "CF", 9: "COF"}

    rows = conn.execute("""
        SELECT p.pos, p.role, c.years, c.current_year, r.composite_score
        FROM players p
        LEFT JOIN contracts c ON p.player_id = c.player_id
        LEFT JOIN latest_ratings r ON p.player_id = r.player_id
        WHERE p.team_id = ? AND p.level = '1'
    """, (my_team,)).fetchall()

    leaving: dict[str, int] = {}
    for r in rows:
        bucket = {11: "SP", 12: "RP", 13: "RP"}.get(r["role"]) or pos_map.get(r["pos"], "COF")
        yrs_left = (r["years"] or 0) - (r["current_year"] or 0) if r["years"] else 0
        if yrs_left <= 2 and (r["composite_score"] or 0) >= 45:
            leaving[bucket] = leaving.get(bucket, 0) + 1

    farm_rows = conn.execute("""
        SELECT pf.bucket, COUNT(*) as cnt
        FROM prospect_fv pf
        JOIN players p ON pf.player_id = p.player_id
        WHERE (p.parent_team_id = ? OR p.team_id = ? OR p.organization_id = ?) AND pf.fv >= 45
        GROUP BY pf.bucket
    """, (my_team, my_team, my_team)).fetchall()
    farm = {r["bucket"]: r["cnt"] for r in farm_rows}

    needs: dict[str, int] = {}
    for bucket in ["C", "1B", "2B", "3B", "SS", "CF", "COF", "SP"]:
        n_leaving = leaving.get(bucket, 0)
        n_farm = farm.get(bucket, 0)
        if n_leaving > 0 and n_farm <= 1:
            needs[bucket] = 2
        elif n_leaving > 0 and n_farm <= 3:
            needs[bucket] = 1
    return needs


def _compute_org_needs_weakness(conn: Any, my_team: Any, primary_lid: Optional[int] = None) -> dict[str, int]:
    """Perpetual arb leagues: positions where MLB starter is below league median
    AND farm has no FV 50+ prospect in that bucket.

    Logic:
    - Hitter positions: compare team's best composite vs league median starter
    - SP: compare team's 3rd-best SP composite vs league median 3rd SP
      (rotation depth matters more than ace quality)
    - Check farm for FV 50+ prospects per bucket
    - Need = starter below median AND no strong farm replacement
    """
    pos_map = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "COF", 8: "CF", 9: "COF"}
    BUCKETS = ["C", "1B", "2B", "3B", "SS", "CF", "COF", "SP"]
    SP_SLOT = 3  # Compare 3rd-best SP (rotation depth indicator)

    # ── Gather all MLB player composites by team and bucket ──
    # Scope to the PRIMARY league — a co-resident top-level league (e.g. NPB in
    # PPL) is also level='1' and would contaminate the league median.
    _pl_clause, _pl_params = primary_league_predicate(primary_lid)
    all_rows = conn.execute(f"""
        SELECT p.pos, p.role, p.team_id, r.composite_score
        FROM players p
        JOIN latest_ratings r ON p.player_id = r.player_id
        WHERE p.level = '1' AND r.composite_score IS NOT NULL AND {_pl_clause}
    """, _pl_params).fetchall()

    # team_id -> bucket -> list of scores (descending sort later)
    team_scores: defaultdict[Any, defaultdict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in all_rows:
        bucket = {11: "SP", 12: "RP", 13: "RP"}.get(r["role"]) or pos_map.get(r["pos"], "COF")
        score = r["composite_score"] or 0
        if bucket in BUCKETS and score > 0:
            team_scores[r["team_id"]][bucket].append(score)

    # ── Extract my team's representative score per bucket ──
    my_rep: dict[str, float] = {}
    for bucket in BUCKETS:
        _mine: dict[str, list[float]] = team_scores.get(my_team, {})
        scores = sorted(_mine.get(bucket, []), reverse=True)
        if bucket == "SP":
            # Use the Nth-best SP as the "depth" indicator
            my_rep[bucket] = scores[SP_SLOT - 1] if len(scores) >= SP_SLOT else (scores[-1] if scores else 0)
        else:
            my_rep[bucket] = scores[0] if scores else 0

    # ── Compute league median representative score per bucket ──
    league_median: dict[str, float] = {}
    for bucket in BUCKETS:
        reps: list[float] = []
        for tid, buckets in team_scores.items():
            scores = sorted(buckets.get(bucket, []), reverse=True)
            if bucket == "SP":
                rep = scores[SP_SLOT - 1] if len(scores) >= SP_SLOT else (scores[-1] if scores else 0)
            else:
                rep = scores[0] if scores else 0
            if rep > 0:
                reps.append(rep)
        reps.sort()
        if reps:
            league_median[bucket] = reps[len(reps) // 2]
        else:
            league_median[bucket] = 50  # fallback

    # ── Farm depth: FV 50+ prospects per bucket ──
    farm_rows = conn.execute("""
        SELECT pf.bucket, COUNT(*) as cnt
        FROM prospect_fv pf
        JOIN players p ON pf.player_id = p.player_id
        WHERE (p.parent_team_id = ? OR p.team_id = ? OR p.organization_id = ?) AND pf.fv >= 50
        GROUP BY pf.bucket
    """, (my_team, my_team, my_team)).fetchall()
    farm_50 = {r["bucket"]: r["cnt"] for r in farm_rows}

    # ── Score needs ──
    needs: dict[str, int] = {}
    for bucket in BUCKETS:
        my_score = my_rep.get(bucket, 0)
        median = league_median.get(bucket, 50)
        gap = median - my_score  # positive = below median
        has_farm_help = farm_50.get(bucket, 0) >= 1

        if gap >= 5 and not has_farm_help:
            needs[bucket] = 2  # Significantly below average, no help coming
        elif gap >= 2 and not has_farm_help:
            needs[bucket] = 1  # Slightly below average, no help coming
        elif gap >= 8:
            # So far below median that even WITH farm help, still a need
            needs[bucket] = 1

    return needs


# ═══════════════════════════════════════════════════════════════════════════
# Strategy — list building and simulation
# ═══════════════════════════════════════════════════════════════════════════

ThresholdFn = Callable[[int, int], float]


def _threshold_fixed(breakpoints: list[tuple[Optional[int], float]]) -> ThresholdFn:
    """Return a threshold function from round-based breakpoints.

    breakpoints: list of (max_round, threshold) tuples, evaluated in order.
    Example: [(2, 40), (4, 50), (None, 75)] means Rd1-2=40, Rd3-4=50, Rd5+=75.
    """
    def fn(pos: int, num_teams: int) -> float:
        rd = (pos - 1) // num_teams + 1
        for max_rd, thresh in breakpoints:
            if max_rd is None or rd <= max_rd:
                return thresh
        return breakpoints[-1][1]
    return fn


def _threshold_sqrt(base: float = 30, scale: float = 6) -> ThresholdFn:
    """Threshold grows as base + scale * sqrt(pos). Widens smoothly with draft position."""
    def fn(pos: int, num_teams: int) -> float:
        return base + scale * math.sqrt(pos)
    return fn


# Default threshold strategy for pick command
PICK_THRESHOLDS = _threshold_sqrt(30, 6)


def _surplus_weight(pos: int) -> float:
    """Position-scaled surplus weight. Heavier early (buy upside), fades later."""
    return 0.02 + 0.06 / math.sqrt(pos)


def build_pick_list(rows: list[Row], adp: dict[int, dict[str, Any]], needs: dict[str, int], num_teams: int,
                    limit: int, threshold_fn: Optional[ThresholdFn] = None,
                    pick_pos: Optional[int] = None, balance_target: float = 0.45, balance_bonus: float = 2.0,
                    settings: Optional[dict[str, Any]] = None) -> list[Row]:
    """Build a ranked list for pre-draft submission using two-list merge.

    List A: Our evaluation (draft_value + position-scaled surplus) — who we want.
    List B: OOTP evaluation (pot_rank from ADP) — when others will take them.

    At each slot, take the best player from List A unless they're far enough
    down List B to survive until our next pick (determined by threshold_fn).

    Surplus weight scales with position: heavier early in the draft (favoring
    youth and upside), fading later where talent alone matters more.

    Balance adjustment: tracks running pitcher/hitter ratio and applies a small
    score bonus to the underrepresented type. Prevents long runs of same-type
    picks that leave the org lopsided. The bonus scales with picks made so it
    has minimal effect early (where talent differences are large) and stronger
    effect in the mid/late rounds (where prospects are clustered in value).

    threshold_fn(pos, num_teams) -> int: how many picks ahead on List B a player
    can be before we grab them. If None, uses PICK_THRESHOLDS default.
    balance_target: target pitcher fraction (0.0-1.0). Default 0.45.
        Overridden by settings if provided.
    balance_bonus: max bonus magnitude per unit of imbalance. Default 2.0.
    settings: Optional dict from draft_settings.load_settings(). When provided,
        per-round parameters are resolved from round groups, overriding
        balance_target and applying ceiling/risk/acc/need scaling per round.
    """
    if threshold_fn is None:
        threshold_fn = PICK_THRESHOLDS

    # Import settings resolver if settings provided
    _resolve: Optional[Callable[[dict[str, Any], int], dict[str, float]]] = None
    if settings:
        from statsplusplus.config.draft_settings import resolve_for_round as _resolve_fn
        _resolve = _resolve_fn

    list_a = sorted(rows, key=lambda r: draft_value(r), reverse=True)
    available = set(r["player_id"] for r in list_a)
    ordered: list[Row] = []

    # Pre-compute static caches
    surplus_cache = {r["player_id"]: r["prospect_surplus"] / 1e6 for r in list_a}
    pot_rank_cache = {r["player_id"]: adp.get(r["player_id"], {}).get("pot_rank", 9999) for r in list_a}
    row_by_id = {r["player_id"]: r for r in list_a}
    bucket_cache = {r["player_id"]: r["bucket"] for r in list_a}

    # Cache draft_value per round-group to avoid redundant recomputation.
    # Key: (player_id, round) or (player_id, None) for no-settings mode.
    _dv_round_cache: dict[tuple[int, Optional[int]], float] = {}

    def _get_dv(pid: int, current_round: int, params: Optional[dict[str, float]]) -> float:
        """Get draft_value for a player in the context of a specific round."""
        cache_key = (pid, current_round if params else None)
        if cache_key not in _dv_round_cache:
            r = row_by_id[pid]
            _dv_round_cache[cache_key] = draft_value(r, needs=needs,
                                                     pick_round=current_round,
                                                     params=params)
        return _dv_round_cache[cache_key]

    def _is_pitcher(pid: int) -> bool:
        return bucket_cache.get(pid, "") in ("SP", "RP")

    # Balance tracking
    pitcher_count = 0
    hitter_count = 0
    prev_round: Optional[int] = None
    current_params: Optional[dict[str, float]] = None

    for pos in range(1, limit + 1):
        if not available:
            break

        current_round = (pos - 1) // num_teams + 1
        threshold = threshold_fn(pos, num_teams)
        sw = _surplus_weight(pos)

        # Resolve per-round settings (only recompute when round changes)
        if settings and _resolve:
            if current_round != prev_round:
                current_params = _resolve(settings, current_round)
                prev_round = current_round
            assert current_params is not None
            active_balance_target = current_params["balance_target"]
            # Override threshold with settings-based survival aggression
            s_base = current_params.get("survival_base", 30)
            s_scale = current_params.get("survival_scale", 6)
            threshold = s_base + s_scale * math.sqrt(pos)
        else:
            active_balance_target = balance_target

        # Compute balance adjustment
        active_balance_bonus = current_params.get("balance_bonus", balance_bonus) if current_params else balance_bonus
        total = pitcher_count + hitter_count
        if total > 0 and active_balance_bonus > 0:
            imbalance = active_balance_target - pitcher_count / total
            effective_bonus = active_balance_bonus * max(1, total / 3)
        else:
            imbalance = 0.0
            effective_bonus = 0.0

        # Score each available player for this position
        scored_list = sorted(
            available,
            key=lambda pid: (_get_dv(pid, current_round, current_params)
                             + surplus_cache[pid] * sw
                             + (imbalance * effective_bonus if _is_pitcher(pid)
                                else -imbalance * effective_bonus)),
            reverse=True
        )

        chosen_id = None
        for pid in scored_list:
            if pid not in available:
                continue
            if pot_rank_cache[pid] <= pos + threshold:
                chosen_id = pid
                break

        # Value gap override: if the best available player's draft_value is
        # significantly above the best player that passes survival, take them
        # regardless. Prevents deferring elite prospects on speculative survival.
        if chosen_id is not None and scored_list:
            best_pid = next((pid for pid in scored_list if pid in available), None)
            if best_pid and best_pid != chosen_id:
                gap = (_get_dv(best_pid, current_round, current_params)
                       - _get_dv(chosen_id, current_round, current_params))
                if gap >= 3.0:
                    chosen_id = best_pid

        if chosen_id is None:
            for pid in scored_list:
                if pid in available:
                    chosen_id = pid
                    break

        if chosen_id:
            ordered.append(row_by_id[chosen_id])
            available.discard(chosen_id)
            if _is_pitcher(chosen_id):
                pitcher_count += 1
            else:
                hitter_count += 1

    return ordered


def build_urgency_list(rows: list[Row], adp: dict[int, dict[str, Any]], needs: dict[str, int], num_teams: int,
                       limit: int) -> list[Row]:
    """Build an urgency-greedy ordered list for auto-draft.

    At each position, prefer players who'll be gone soon unless a sleeper
    is significantly better. Threshold fades in later rounds.
    """
    available = list(rows)
    ordered: list[Row] = []

    for pos in range(1, limit + 1):
        if not available:
            break

        current_round = (pos - 1) // num_teams + 1
        next_chunk_end = pos + num_teams

        now_or_never: list[Row] = []
        can_wait: list[Row] = []
        for r in available:
            a = adp.get(r["player_id"], {})
            if a.get("pot_rank", 9999) <= next_chunk_end:
                now_or_never.append(r)
            else:
                can_wait.append(r)

        best_urgent = max(now_or_never,
                          key=lambda r: draft_value(r, needs, current_round)) if now_or_never else None
        best_wait = max(can_wait,
                        key=lambda r: draft_value(r, needs, current_round)) if can_wait else None

        if best_urgent and best_wait:
            urgent_val = draft_value(best_urgent, needs, current_round)
            wait_val = draft_value(best_wait, needs, current_round)
            if current_round <= 2:
                threshold = 10
            elif current_round <= 4:
                threshold = 5
            else:
                threshold = 0
            chosen = best_wait if wait_val >= urgent_val + threshold else best_urgent
        elif best_urgent:
            chosen = best_urgent
        else:
            chosen = best_wait

        ordered.append(chosen)
        available.remove(chosen)

    return ordered


def simulate_draft(rows: list[Row], adp: dict[int, dict[str, Any]], needs: dict[str, int], num_teams: int,
                   pick_pos: int, num_rounds: int, seed: Optional[int] = None,
                   settings: Optional[dict[str, Any]] = None
                   ) -> tuple[list[tuple[int, int, Row]], list[list[tuple[int, Row, bool]]]]:
    """Simulate a draft. Returns (our_picks, other_picks_by_round).

    Other teams pick by POT rank with randomization (weighted top-8).
    We pick by taking the top remaining player from our pre-built pick list,
    which uses the same two-list merge logic as the `pick` command.

    our_picks: list of (round, slot, row)
    other_picks_by_round: list of lists of (slot, row, is_ours)
    """
    rng = random.Random(seed)

    # Pre-generate our ranked list (full pool, same algorithm as pick command)
    our_list = build_pick_list(rows, adp, needs, num_teams, len(rows),
                               settings=settings)
    our_list_ids = [r["player_id"] for r in our_list]

    pot_board = sorted(rows, key=lambda r: (-(r["pot"] or 0), r["age"] or 99))

    available = set(r["player_id"] for r in rows)
    our_picks: list[tuple[int, int, Row]] = []
    other_picks_by_round: list[list[tuple[int, Row, bool]]] = []

    for rd in range(1, num_rounds + 1):
        round_picks: list[tuple[int, Row, bool]] = []

        for slot in range(1, num_teams + 1):
            if not available:
                break
            if slot == pick_pos:
                # Take the top remaining player from our pre-built list
                chosen = None
                for pid in our_list_ids:
                    if pid in available:
                        chosen = next(r for r in our_list if r["player_id"] == pid)
                        break
                if chosen is None:
                    break

                our_picks.append((rd, slot, chosen))
                available.discard(chosen["player_id"])
                round_picks.append((slot, chosen, True))
            else:
                overall = (rd - 1) * num_teams + slot
                # Window size scales with draft position: early picks consider
                # fewer players (consensus), later picks cast a wider net
                window = int(8 + overall * 0.15)
                candidates = [r for r in pot_board if r["player_id"] in available][:window]
                if candidates:
                    # Randomness scales with pick number: early picks are more
                    # predictable, later picks get chaotic.
                    exp = max(1.0, 2.8 - overall * 0.018)
                    weights = [1.0 / (i + 1) ** exp for i in range(len(candidates))]
                    pick = rng.choices(candidates, weights=weights, k=1)[0]
                    available.discard(pick["player_id"])
                    round_picks.append((slot, pick, False))

        other_picks_by_round.append(round_picks)

    return our_picks, other_picks_by_round
