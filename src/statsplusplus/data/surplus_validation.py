"""Unified surplus validation suite: one runner, one structured report, any league DB.

Reads the stored evaluation through a read-only connection (prospects from the
``prospect_fv`` view, everyone else from the ``evaluated_player`` view, both at the latest
evaluation date) and reports whether dollar surplus behaves sensibly. It reports and never tunes: the
thresholds below are module constants, nothing here feeds back into any model, and no
stored value is written.

Each check returns a :class:`Check` with a status (``pass`` / ``warn`` / ``fail`` /
``skip``), the numbers behind it and a one-line detail. A check that has too little data
returns ``skip``; a check that raises is reported as ``fail`` and never stops the others.

Run it::

    python3 -m statsplusplus.data.surplus_validation [--league SLUG] [--json]

The exit code is 1 only when a check ``fail``\\ s. A league that has no stored evaluation yet
(before its first ``fv_calc``) reports every check as ``skip``.

Check 1 passes at Spearman >= 0.8 and warns below it. The spec only names the below-0.65
case; 0.65 to 0.8 also warns (a middling link is worth a look), and the detail marks
anything under 0.65 as weak.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from statsplusplus.data.calibrate import HITTER_BUCKETS, PITCHER_BUCKETS
from statsplusplus.data.evaluation_store import latest_evaluation_date

PASS, WARN, FAIL, SKIP = "pass", "warn", "fail", "skip"

# Thresholds (proposals from the #29 spec; this harness reports, it does not tune).
PROSPECT_RHO_PASS = 0.8          # Spearman(fv_continuous, surplus) at or above this passes
PROSPECT_RHO_WEAK = 0.65         # below this the detail calls the link weak (0.65 to 0.8 still warns)
BOTTOM_N = 25
MIN_PROSPECTS = 10
FV_LEVELS = (40, 45, 50, 55, 60, 65, 70)
FV_TOLERANCE = 0.5               # "same FV" means within this of the level
BUCKET_RATIO_RANGE = (0.6, 1.67)
MIN_BUCKET_PLAYERS = 3
FV_BAND_WIDTH = 5
MIN_BAND_PLAYERS = 10
BAND_VIOLATIONS_ALLOWED = 1


@dataclass(frozen=True)
class Check:
    """One check's outcome. ``metrics`` holds JSON-ready numbers behind the status."""
    name: str
    status: str
    detail: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Row:
    """One stored evaluation, the fields the checks read."""
    player_id: int
    bucket: str
    age: int
    fv: float
    surplus: float
    confidence: float


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ranks(values: list[float]) -> list[float]:
    """Average ranks (ties share the mean of their positions)."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(xs: list[float], ys: list[float]) -> Optional[float]:
    """Spearman rank correlation, or None when it is undefined (under 3 points or a constant series)."""
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = st.fmean(rx), st.fmean(ry)
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    if sxx == 0 or syy == 0:
        return None
    return float(sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / (sxx * syy) ** 0.5)


def open_readonly(league_dir: Path) -> sqlite3.Connection:
    """Open ``league.db`` read-only (never creates or migrates anything)."""
    db = Path(league_dir) / "league.db"
    if not db.exists():
        raise FileNotFoundError(f"no league.db in {league_dir}")
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def _has(conn: sqlite3.Connection, *names: str) -> bool:
    found = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
    return all(n in found for n in names)


def load_prospects(conn: sqlite3.Connection) -> list[Row]:
    """The prospect population: ``prospect_fv`` (age <= 25, stats not yet dominant) at the latest evaluation date."""
    date = latest_evaluation_date(conn)
    cur = conn.execute("""SELECT player_id, bucket, fv_continuous, prospect_surplus FROM prospect_fv
                          WHERE eval_date = ? AND fv_continuous IS NOT NULL AND prospect_surplus IS NOT NULL""", (date,))
    return [Row(r["player_id"], r["bucket"] or "", 0, r["fv_continuous"], r["prospect_surplus"], 0.0) for r in cur]


def load_rows(conn: sqlite3.Connection) -> list[Row]:
    """Every evaluated player with an FV and a surplus at the latest evaluation date (``evaluated_player``)."""
    date = latest_evaluation_date(conn)
    cur = conn.execute("""SELECT player_id, bucket, age, fv_continuous, surplus, stat_confidence FROM evaluated_player
                          WHERE eval_date = ? AND fv_continuous IS NOT NULL AND surplus IS NOT NULL
                            AND age IS NOT NULL""", (date,))
    return [Row(r["player_id"], r["bucket"] or "", r["age"], r["fv_continuous"], r["surplus"],
                r["stat_confidence"] if r["stat_confidence"] is not None else 1.0) for r in cur]


def _skip(name: str, why: str) -> Check:
    return Check(name, SKIP, why)


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def check_prospects(rows: list[Row]) -> Check:
    """1. Prospect surplus follows FV, and the lowest-FV prospects sit at or below the median surplus."""
    name = "prospects"
    pros = rows
    if len(pros) < MIN_PROSPECTS:
        return _skip(name, f"{len(pros)} prospects (need {MIN_PROSPECTS})")
    rho = spearman([r.fv for r in pros], [r.surplus for r in pros])
    if rho is None:
        return _skip(name, "FV or surplus is constant across prospects")
    median = st.median(r.surplus for r in pros)
    bottom = sorted(pros, key=lambda r: r.fv)[:BOTTOM_N]
    bottom_median = st.median(r.surplus for r in bottom)
    ok_rho, ok_bottom = rho >= PROSPECT_RHO_PASS, bottom_median <= median
    metrics = {"n": len(pros), "spearman": round(rho, 3), "median_surplus": median,
               "bottom_n": len(bottom), "bottom_median_surplus": bottom_median}
    if ok_rho and ok_bottom:
        return Check(name, PASS, f"Spearman {rho:.2f} over {len(pros)} prospects", metrics)
    notes = []
    if not ok_rho:
        notes.append(f"Spearman {rho:.2f} below {PROSPECT_RHO_PASS}" + (" (weak)" if rho < PROSPECT_RHO_WEAK else ""))
    if not ok_bottom:
        notes.append("lowest-FV prospects sit above the median surplus")
    return Check(name, WARN, "; ".join(notes), metrics)


def _median_by_bucket(rows: list[Row], level: int) -> dict[str, float]:
    by: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        if abs(r.fv - level) <= FV_TOLERANCE:
            by[r.bucket].append(r.surplus)
    return {b: st.median(v) for b, v in by.items() if len(v) >= MIN_BUCKET_PLAYERS}


def check_cross_position(rows: list[Row]) -> Check:
    """2. At the same FV, hitter positions are worth about the same. SP and RP are reported apart.

    A level where a hitter position's median surplus is zero or below has no meaningful ratio; that is the widest
    possible gap, so it is a warn with the medians shown."""
    name = "cross_position"
    hi = BUCKET_RATIO_RANGE[1]   # the ratio is max/min, so only the upper end can bind
    levels: dict[str, Any] = {}
    worst = 1.0
    uncomputable: list[str] = []
    for level in FV_LEVELS:
        med = _median_by_bucket(rows, level)
        hitters = {b: v for b, v in med.items() if b in HITTER_BUCKETS}
        entry: dict[str, Any] = {"pitchers": {b: v for b, v in med.items() if b in PITCHER_BUCKETS}}
        if len(hitters) >= 2:
            if min(hitters.values()) > 0:
                ratio = max(hitters.values()) / min(hitters.values())
                entry.update(hitter_ratio=round(ratio, 2), hitter_buckets=len(hitters))
                worst = max(worst, ratio)
            else:
                entry.update(hitter_medians=hitters)
                uncomputable.append(str(level))
        levels[str(level)] = entry
    if not any("hitter_ratio" in e or "hitter_medians" in e for e in levels.values()):
        return Check(name, SKIP, "no FV level has two hitter positions with enough players", {"levels": levels})
    metrics = {"worst_hitter_ratio": round(worst, 2), "levels": levels, "uncomputable_levels": uncomputable}
    if uncomputable:
        return Check(name, WARN, f"a hitter position's median surplus is zero or below at FV {', '.join(uncomputable)}",
                     metrics)
    if worst <= hi:
        return Check(name, PASS, f"hitter positions within {worst:.2f}x at every FV level", metrics)
    return Check(name, WARN, f"hitter positions differ by {worst:.2f}x at one FV level (limit {hi}x)", metrics)


def check_age_at_fixed_fv(rows: list[Row]) -> Check:
    """4. Within an FV band, an older player is not worth more than a younger one."""
    name = "age_at_fixed_fv"
    bands: dict[int, list[Row]] = defaultdict(list)
    for r in rows:
        bands[int(r.fv // FV_BAND_WIDTH) * FV_BAND_WIDTH].append(r)
    results: dict[str, Optional[float]] = {}
    violations = []
    for lo_fv, members in sorted(bands.items()):
        if len(members) < MIN_BAND_PLAYERS:
            continue
        rho = spearman([float(m.age) for m in members], [m.surplus for m in members])
        if rho is None:
            continue
        results[f"{lo_fv}-{lo_fv + FV_BAND_WIDTH}"] = round(rho, 3)
        if rho > 0:
            violations.append(f"{lo_fv}-{lo_fv + FV_BAND_WIDTH}")
    if not results:
        return _skip(name, f"no FV band with {MIN_BAND_PLAYERS}+ players and varied ages")
    metrics = {"band_spearman": results, "violations": violations}
    if len(violations) <= BAND_VIOLATIONS_ALLOWED:
        return Check(name, PASS, f"{len(violations)} of {len(results)} bands slope upward with age", metrics)
    return Check(name, WARN, f"surplus rises with age in bands {', '.join(violations)}", metrics)


CHECK_NAMES = ("prospects", "cross_position", "age_at_fixed_fv")


def run_checks(league_dir: Path) -> list[Check]:
    """Run every check on a league DB. A failing check is reported, never raised."""
    try:
        conn = open_readonly(league_dir)
    except Exception as e:  # noqa: BLE001 - report as one failed check
        return [Check("open_db", FAIL, f"{type(e).__name__}: {e}")]
    try:
        try:
            ready = _has(conn, "player_evaluation", "prospect_fv", "evaluated_player") \
                and latest_evaluation_date(conn) is not None
        except Exception as e:  # noqa: BLE001
            return [Check("load_evaluations", FAIL, f"{type(e).__name__}: {e}")]
        if not ready:
            return [_skip(n, "no stored evaluation yet (run a refresh first)") for n in CHECK_NAMES]
        jobs: list[tuple[str, Callable[[], Check]]] = [
            ("prospects", lambda: check_prospects(load_prospects(conn))),
            ("cross_position", lambda: check_cross_position(load_rows(conn))),
            ("age_at_fixed_fv", lambda: check_age_at_fixed_fv(load_rows(conn))),
        ]
        out: list[Check] = []
        for name, job in jobs:
            try:
                out.append(job())
            except Exception as e:  # noqa: BLE001 - one broken check must not hide the others
                out.append(Check(name, FAIL, f"{type(e).__name__}: {e}"))
        return out
    finally:
        conn.close()


def format_report(checks: list[Check]) -> str:
    lines = []
    for c in checks:
        lines.append(f"{c.status.upper():5} {c.name}: {c.detail}")
    counts = {s: sum(c.status == s for c in checks) for s in (PASS, WARN, FAIL, SKIP)}
    lines.append("summary: " + ", ".join(f"{n} {s}" for s, n in counts.items()))
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Surplus validation report (read-only, reports and never tunes).")
    ap.add_argument("--league", help="league slug (default: the active league)")
    ap.add_argument("--league-dir", help="path to a league directory (overrides --league)")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)
    from statsplusplus.config.league_context import get_league_dir
    checks = run_checks(Path(args.league_dir) if args.league_dir else get_league_dir(args.league))
    print(json.dumps([asdict(c) for c in checks], indent=2) if args.json else format_report(checks))
    return 1 if any(c.status == FAIL for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
