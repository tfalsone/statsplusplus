"""Polite, resumable historical ratings backfill CLI (``spp-backfill-ratings``, #54).

Uses StatsPlus's token-authenticated ``/ratings?date=YYYY-MM-DD`` endpoint
(5+ years of historical snapshots, rate-limited to 1 uncached past-date render
every 15 minutes per team) to backfill ``ratings_history`` for newly onboarded
leagues or research baselines without violating rate limits.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import date as _date
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from statsplusplus.client import statsplus as client
from statsplusplus.config.league_context import get_league_dir
from statsplusplus.data import db, refresh
from statsplusplus.utils.fileio import atomic_write_text

log = logging.getLogger("statspp.backfill_ratings")

DEFAULT_MIN_INTERVAL_SECS = 905.0   # 15 min StatsPlus past-date limit + 5s margin
STATE_FILENAME = "ratings_backfill_state.json"

# Plain-text response fragments indicating StatsPlus genuinely has no snapshot
# for a requested past date (safe to record in empty_dates and skip on resume).
_NO_DATA_HINTS = (
    "no ratings",
    "no data",
    "not found",
    "no snapshot",
    "no history",
    "before league",
    "invalid date",
    "no records",
)


def _is_no_data_error(exc: ValueError) -> bool:
    msg = str(exc).lower()
    return any(hint in msg for hint in _NO_DATA_HINTS)


def generate_target_dates(
    end_date: str,
    *,
    years: int = 5,
    recent_years: int = 2,
) -> list[str]:
    """Build chronological target snapshot dates matching StatsPlus retention.

    - Older than ``recent_years`` back to ``years``: semi-annual (Jan 1, Jul 1).
    - Within the last ``recent_years`` up to ``end_date``: monthly (1st of month).
    """
    end = _date.fromisoformat(end_date)
    start_year = end.year - max(0, years)
    recent_cutoff = _date(end.year - max(0, recent_years), end.month, 1)
    targets: list[str] = []
    for yr in range(start_year, end.year + 1):
        for mo in range(1, 13):
            d = _date(yr, mo, 1)
            if d > end:
                continue
            if d < recent_cutoff and mo not in (1, 7):
                continue
            targets.append(d.isoformat())
    return targets


def _state_path(league_dir: Path) -> Path:
    return league_dir / "config" / STATE_FILENAME


def load_backfill_state(league_dir: Path) -> dict[str, Any]:
    path = _state_path(league_dir)
    if not path.exists():
        return {"completed": [], "empty_dates": [], "last_pull_ts": 0.0}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"completed": [], "empty_dates": [], "last_pull_ts": 0.0}
        return {
            "completed": list(data.get("completed") or []),
            "empty_dates": list(data.get("empty_dates") or []),
            "last_pull_ts": float(data.get("last_pull_ts") or 0.0),
        }
    except (OSError, ValueError):
        return {"completed": [], "empty_dates": [], "last_pull_ts": 0.0}


def save_backfill_state(league_dir: Path, state: dict[str, Any]) -> Path:
    path = _state_path(league_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(state, indent=2) + "\n")
    return path


def pending_dates(
    conn: Any,
    target_dates: Sequence[str],
    state: dict[str, Any],
    *,
    force_dates: bool = False,
) -> list[str]:
    """Return target dates that still need fetching (skipping already-stored months/dates).

    When ``force_dates=False``, deduplicates same-month targets (keeping the
    first date per ``YYYY-MM``) to match ``_snapshot_ratings_history``'s
    one-snapshot-per-month invariant.
    """
    if force_dates:
        return list(target_dates)
    existing_months = {
        str(r[0])[:7]
        for r in conn.execute("SELECT DISTINCT snapshot_date FROM ratings_history").fetchall()
        if r[0]
    }
    done = set(state.get("completed") or []) | set(state.get("empty_dates") or [])
    out: list[str] = []
    seen_months: set[str] = set()
    for d in target_dates:
        ym = d[:7]
        if d in done or ym in existing_months or ym in seen_months:
            continue
        seen_months.add(ym)
        out.append(d)
    return out


def backfill_ratings(
    league_dir: Path,
    *,
    dates: Optional[Sequence[str]] = None,
    years: int = 5,
    recent_years: int = 2,
    max_dates: Optional[int] = None,
    min_interval_secs: float = DEFAULT_MIN_INTERVAL_SECS,
    osa: bool = False,
    dry_run: bool = False,
    force_dates: bool = False,
    sleep_fn: Callable[[float], None] = time.sleep,
    now_fn: Callable[[], float] = time.time,
) -> dict[str, Any]:
    """Backfill historical ``ratings_history`` snapshots with polite 15-min pacing.

    Resumable and idempotent across runs: tracks completed/empty dates in
    ``config/ratings_backfill_state.json`` and skips months already present in
    ``ratings_history``. Acquires ``.refresh.lock`` per snapshot write (outside
    the 15-minute pacing sleep) so multi-hour backfills never hit the 1-hour
    stale-lock threshold or block normal refreshes while sleeping.
    """
    if max_dates is not None and max_dates < 0:
        raise ValueError(f"max_dates must be >= 0 (got {max_dates})")

    db.init_schema(league_dir)
    state_cfg_path = league_dir / "config" / "state.json"
    end_date = None
    if state_cfg_path.exists():
        try:
            end_date = json.loads(state_cfg_path.read_text(encoding="utf-8")).get("game_date")
        except (OSError, ValueError):
            end_date = None

    if dates is not None:
        validated = [client.validate_iso_date(d) for d in dates]
        targets = sorted(dict.fromkeys(validated))
    else:
        if not end_date:
            raise ValueError("Cannot derive target dates: config/state.json has no game_date (pass --dates).")
        targets = generate_target_dates(str(end_date), years=years, recent_years=recent_years)

    bf_state = load_backfill_state(league_dir)
    conn = db.get_connection(league_dir)
    try:
        all_todo = pending_dates(conn, targets, bf_state, force_dates=force_dates)
    finally:
        conn.close()

    skipped = len(targets) - len(all_todo)
    todo = all_todo[:max_dates] if max_dates is not None else list(all_todo)
    deferred = len(all_todo) - len(todo)

    summary: dict[str, Any] = {
        "planned": list(todo),
        "fetched": [],
        "empty": [],
        "skipped": skipped,
        "deferred": deferred,
        "rows_written": 0,
        "dry_run": dry_run,
    }
    if dry_run or not todo:
        return summary

    for idx, snap_date in enumerate(todo):
        last_ts = float(bf_state.get("last_pull_ts") or 0.0)
        if last_ts > 0.0 and min_interval_secs > 0.0:
            elapsed = now_fn() - last_ts
            if elapsed < min_interval_secs:
                wait = min_interval_secs - elapsed
                log.info("backfill: polite pacing — sleeping %.0fs before %s", wait, snap_date)
                sleep_fn(wait)

        rows: Optional[list[dict[str, Any]]] = None
        for attempt in range(2):
            try:
                rows = client.get_ratings(date=snap_date, osa=osa)
                bf_state["last_pull_ts"] = now_fn()
                break
            except client.RateLimitedError as exc:
                wait = max(float(exc.seconds) + 5.0, min_interval_secs)
                if attempt == 0:
                    log.warning("backfill: rate limited on %s — backing off %.0fs", snap_date, wait)
                    sleep_fn(wait)
                    continue
                raise
            except ValueError as exc:
                if not _is_no_data_error(exc):
                    raise
                # Past-date no-data response (e.g. before league start): record & skip
                log.warning("backfill: skipping %s (%s)", snap_date, exc)
                bf_state["last_pull_ts"] = now_fn()
                if snap_date not in bf_state["empty_dates"]:
                    bf_state["empty_dates"].append(snap_date)
                save_backfill_state(league_dir, bf_state)
                summary["empty"].append(snap_date)
                rows = None
                break

        if rows is None:
            continue
        if not rows:
            if snap_date not in bf_state["empty_dates"]:
                bf_state["empty_dates"].append(snap_date)
            save_backfill_state(league_dir, bf_state)
            summary["empty"].append(snap_date)
            continue

        ok, detail = refresh.acquire_refresh_lock(league_dir)
        if not ok:
            raise RuntimeError(f"Could not acquire refresh lock: {detail}")
        try:
            conn = db.get_connection(league_dir)
            try:
                written: int = refresh._snapshot_ratings_history(  # type: ignore[no-untyped-call]
                    conn, rows, snap_date, force=force_dates
                )
                conn.commit()
            finally:
                conn.close()
        finally:
            refresh.release_refresh_lock(league_dir)

        if snap_date not in bf_state["completed"]:
            bf_state["completed"].append(snap_date)
        save_backfill_state(league_dir, bf_state)
        summary["fetched"].append(snap_date)
        summary["rows_written"] += written
        log.info("backfill: %d/%d stored %d rows for %s", idx + 1, len(todo), written, snap_date)

    return summary


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="spp-backfill-ratings",
        description="Politely backfill historical ratings_history snapshots via /ratings?date=YYYY-MM-DD.",
    )
    parser.add_argument("--years", type=int, default=5, help="Total years of history to cover (default: 5)")
    parser.add_argument("--recent-years", type=int, default=2, help="Years with monthly cadence (default: 2)")
    parser.add_argument("--dates", type=str, default=None, help="Explicit comma-separated YYYY-MM-DD dates")
    parser.add_argument("--max-dates", type=int, default=None, help="Stop after fetching at most N dates")
    parser.add_argument(
        "--min-interval", type=float, default=DEFAULT_MIN_INTERVAL_SECS,
        help="Minimum seconds between uncached past-date requests (default: 905)",
    )
    parser.add_argument("--osa", action="store_true", help="Request OSA ratings (&osa=1)")
    parser.add_argument("--force-dates", action="store_true", help="Re-fetch dates even if month exists")
    parser.add_argument("--dry-run", action="store_true", help="Print planned dates without calling the API")
    args = parser.parse_args(argv)

    explicit_dates = [d.strip() for d in args.dates.split(",") if d.strip()] if args.dates else None
    league_dir = get_league_dir()
    res = backfill_ratings(
        league_dir,
        dates=explicit_dates,
        years=args.years,
        recent_years=args.recent_years,
        max_dates=args.max_dates,
        min_interval_secs=args.min_interval,
        osa=args.osa,
        dry_run=args.dry_run,
        force_dates=args.force_dates,
    )
    if args.dry_run:
        print(
            f"Dry run: {len(res['planned'])} dates planned "
            f"({res['skipped']} skipped, {res['deferred']} deferred): {res['planned']}"
        )
    else:
        print(
            f"Backfill complete: {len(res['fetched'])} fetched ({res['rows_written']} rows), "
            f"{len(res['empty'])} empty, {res['skipped']} skipped, {res['deferred']} deferred."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
