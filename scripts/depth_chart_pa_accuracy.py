#!/usr/bin/env python3
"""
depth_chart_pa_accuracy.py — How well does the depth-chart hitter allocator predict plate appearances?

Replays ``projections.allocate_playing_time`` (+ ``backfill_dh``) on past team-seasons and compares the
predicted PA per hitter with the PA he actually had (``mlb_batting_stats``). Read-only: the database is
opened ``mode=ro`` and nothing is written except the optional --out report.

Usage:
  python3 scripts/depth_chart_pa_accuracy.py --league-dir /tmp/snap/<league>
  python3 scripts/depth_chart_pa_accuracy.py --league-dir /tmp/snap/<league> --out base.json
  python3 scripts/depth_chart_pa_accuracy.py --league-dir /tmp/snap/<league> --baseline base.json

Run it on a snapshot copy of a league (sqlite3 backup), never on the live data/ directory.
Exit code 0 when at least one team-season was scored, 1 when none was, 2 on a usage or baseline mismatch.

Inputs for season Y (what the depth chart would have known before opening day):
  * ratings: each hitter's row in the earliest ``ratings_history`` snapshot of Y. A hitter missing from it falls
    back to his own earliest snapshot in Y if it is dated no later than LATE_DAYS after the season's first
    game (counted as "late"; the late dates are reported). A hitter with no snapshot in that window is
    dropped (counted); a hitter whose only rows in the window have no composite is counted as "null comp".
    A season whose earliest snapshot is after its first played game is "leaky" and is skipped unless
    --include-leaky is given; seasons with fewer than 95% of the prior season's played games are skipped as
    unfinished.
  * model epoch: each row carries the model epoch its composite was written under (NULL = 0). Rows from
    another epoch than the current code's are excluded (counted) unless --allow-mixed-epochs is given; the
    epoch mix of the rows used is reported per season. The exclusion compares with the code's epoch
    (``constants.MODEL_EPOCH``); the league's stored evaluation epoch is printed beside it for reference. When
    the exclusion leaves nothing to score the report
    says so and the exit code is 1.
  * positions: ``assign_diamond_positions`` from year Y-1 fielding and batting games with that team, as the
    page does for year 1.
  * splits: the page ranks by platoon-split OPS+ and gives platoon floors from ``cntct_l`` / ``cntct_r`` etc.
    Those are built the page's way when ``ratings_history`` has the split columns; when it does not they are
    not available point-in-time and are left out (the allocator then ranks on WAR alone, no platoon floors).
    The report says which.

Limits (printed with every report):
  * strength: the page uses the stored value path's WAR; only the latest evaluation's path is stored, so the
    harness uses the league's run-space chain WAR of the snapshot composite at the hitter's primary Y-1
    position. Leagues without run-space calibration are skipped.
  * roster: the hitters who batted for the team in Y (bench players who never batted are not known
    point-in-time). Absolute accuracy reads a little high; compare runs against each other.
  * traded hitters (batted for more than one team in Y) are allocated with each team but excluded from the
    PA metric, since a full-season prediction does not fit a partial stint. Hitters the harness could not rate
    (dropped, null composite, other epoch) are left out of the PA metric too: they are predicted 0 PA by
    construction, so counting them would measure the exclusion, not the allocator.
  * calibration: the run-space calibration that turns a composite into WAR is today's, fit on data that
    includes the seasons being scored.
  * A before/after delta from this harness is a regression tripwire, not production-equivalent evidence: the
    page ranks on platoon splits and the stored value-path WAR, which the harness can only partly replay.

Metrics (hitters with predicted or actual PA of at least MIN_PA):
  * within_100: share of those hitters whose predicted PA is within 100 of actual.
  * slot_match: share of starters (the first entry at each position) whose slot is the position he
    started most that year, by games started: fielding starts per position against DH starts (batting
    starts minus fielding starts), so pinch-hit appearances do not count as DH games.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))

from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as _store  # noqa: E402
from statsplusplus.evaluation import service as _svc  # noqa: E402
from statsplusplus.projections import (  # noqa: E402
    DEFAULT_TEAM_PA, allocate_playing_time, assign_diamond_positions, backfill_dh, project_ops_plus,
    project_ops_plus_splits)

MIN_PA = 50          # a hitter counts when predicted or actual PA reaches this
WITHIN = 100         # "accurate" means within this many PA
POS_NUM = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "LF", 8: "CF", 9: "RF", 10: "DH"}
BUCKET_OF = {"C": "C", "1B": "1B", "2B": "2B", "3B": "3B", "SS": "SS", "LF": "COF", "CF": "CF",
             "RF": "COF", "DH": "1B"}
RATING_COLS = ("c", "ss", "second_b", "third_b", "first_b", "lf", "cf", "rf")
SPLIT_COLS = ("cntct_l", "cntct_r", "gap_l", "gap_r", "pow_l", "pow_r", "eye_l", "eye_r")
FIELD_POSITIONS = ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH")
LATE_DAYS = 14      # a fallback snapshot may be at most this many days after the season's first game
COUNT_KEYS = ("hitters", "within", "starters", "slot_hits", "team_seasons", "dropped", "late_snapshot",
              "null_composite", "epoch_excluded", "traded")
LIMITS = (
    "strength: run-space chain WAR of the snapshot composite (the page uses the stored value path, which is "
    "only kept for the latest evaluation)",
    "roster: hitters who batted for the team that season (bench players with no PA are not known)",
    "traded hitters: allocated with each team, excluded from the PA metric",
    "calibration: today's run-space calibration converts composite to WAR, and it was fit on data that includes "
    "the seasons scored here",
)
TRIPWIRE = ("A before/after delta here is a regression tripwire, not production-equivalent evidence: the page "
            "ranks on platoon splits and the stored value-path WAR.")


def primary_position(fielding_g: dict[int, int], bat_g: int) -> Optional[str]:
    """The position a hitter played most: a fielding position, or DH when his non-fielding games lead.

    Scoring passes games started (fielding starts per position, batting starts) so pinch-hit games are not DH.
    """
    field = {POS_NUM[p]: g for p, g in fielding_g.items() if p in POS_NUM and p != 10 and g}
    dh_g = max((bat_g or 0) - sum(field.values()), 0)
    best = max(field.items(), key=lambda kv: kv[1], default=None)
    if best is None:
        return "DH" if dh_g > 0 else None
    return "DH" if dh_g > best[1] else best[0]


def score_team_season(pos_result: dict[str, list[dict[str, Any]]], actual_pa: dict[int, int],
                      primary: dict[int, Optional[str]], exclude: frozenset[int] = frozenset()) -> dict[str, int]:
    """Counts for one team-season from an allocator result.

    Returns hitters / within (PA accuracy; ``exclude`` ids are left out) and starters / slot_hits (slot accuracy).
    """
    predicted: dict[int, float] = defaultdict(float)
    for entries in pos_result.values():
        for e in entries:
            predicted[e["player_id"]] += e.get("pa", 0)
    hitters = within = 0
    for pid in (set(predicted) | set(actual_pa)) - exclude:
        pred, act = predicted.get(pid, 0.0), actual_pa.get(pid, 0)
        if max(pred, act) < MIN_PA:
            continue
        hitters += 1
        within += abs(pred - act) <= WITHIN
    starters = slot_hits = 0
    for pos in FIELD_POSITIONS:
        entries = [e for e in pos_result.get(pos, []) if e.get("pa", 0) > 0]
        if not entries:
            continue
        starters += 1
        slot_hits += primary.get(entries[0]["player_id"]) == pos
    return {"hitters": hitters, "within": int(within), "starters": starters, "slot_hits": slot_hits}


_PLAYED = "(game_type = 0 OR game_type IS NULL) AND played = 1"


def _season_starts(conn: sqlite3.Connection) -> dict[int, str]:
    return {int(y): d for y, d in conn.execute(
        f"SELECT substr(date, 1, 4), MIN(date) FROM games WHERE {_PLAYED} GROUP BY 1") if y and y.isdigit()}


def _season_games(conn: sqlite3.Connection) -> dict[int, int]:
    return {int(y): n for y, n in conn.execute(
        f"SELECT substr(date, 1, 4), COUNT(*) FROM games WHERE {_PLAYED} GROUP BY 1") if y and y.isdigit()}


def _earliest_snapshots(conn: sqlite3.Connection) -> dict[int, str]:
    return {int(y): d for y, d in conn.execute(
        "SELECT substr(snapshot_date, 1, 4), MIN(snapshot_date) FROM ratings_history GROUP BY 1")}


def _history_columns(conn: sqlite3.Connection) -> set[str]:
    return {r[1] for r in conn.execute("PRAGMA table_info(ratings_history)")}


def has_split_columns(conn: sqlite3.Connection, cols: Optional[set[str]] = None) -> bool:
    return set(SPLIT_COLS) <= (_history_columns(conn) if cols is None else cols)


def _plus_days(date: str, days: int) -> str:
    from datetime import date as _d, timedelta
    return (_d.fromisoformat(date[:10]) + timedelta(days=days)).isoformat()


def team_season_inputs(conn: sqlite3.Connection, ctx: Any, team_id: int, year: int, snap: str,
                       splits: bool, *, first_game: Optional[str] = None, epoch: Optional[int] = None,
                       allow_mixed_epochs: bool = False, has_epoch: Optional[bool] = None
                       ) -> Optional[dict[str, Any]]:
    """Allocator input and scoring context for one team-season, or None when the team had no batters.

    Keys: by_pos (allocator input), actual (PA), primary (slot started most), traded (ids who batted for
    another team too), dropped (hitters with no snapshot in the window), late_snapshot / late_dates (hitters on
    their own later snapshot), null_composite, epoch_excluded, epochs ({epoch: hitters used}), unscored (ids of
    the hitters not rated: dropped, null composite or other epoch).
    ``first_game`` caps the fallback at LATE_DAYS after it; ``epoch`` is the code's model epoch; ``has_epoch``
    says whether ratings_history has the model_epoch column (read once per league by ``run_league``).
    """
    epoch = _svc.model_epoch() if epoch is None else epoch
    cap = max(snap, _plus_days(first_game, LATE_DAYS)) if first_game else snap
    batters = conn.execute(
        "SELECT player_id, SUM(pa) pa FROM mlb_batting_stats WHERE team_id=? AND year=? AND split_id=1 "
        "GROUP BY player_id HAVING SUM(pa) > 0", (team_id, year)).fetchall()
    ids = [r[0] for r in batters]
    if not ids:
        return None
    actual = {r[0]: int(r[1]) for r in batters}
    marks = ",".join("?" * len(ids))
    roles = {r[0]: r[1] for r in conn.execute(f"SELECT player_id, role FROM players WHERE player_id IN ({marks})", ids)}
    traded = frozenset(r[0] for r in conn.execute(
        f"SELECT player_id FROM mlb_batting_stats WHERE year=? AND split_id=1 AND pa > 0 AND player_id IN ({marks}) "
        f"GROUP BY player_id HAVING COUNT(DISTINCT team_id) > 1", [year, *ids]))
    # Each hitter's row at the season snapshot, else his own earliest snapshot in the window.
    rating_rows: dict[int, Any] = {}
    seen_null: set[int] = set()
    for r in conn.execute(
            f"SELECT * FROM ratings_history WHERE snapshot_date >= ? AND snapshot_date <= ? "
            f"AND player_id IN ({marks}) ORDER BY player_id, snapshot_date", [f"{year}-01-01", cap, *ids]):
        pid = r["player_id"]
        if pid in rating_rows:
            continue
        if r["composite_score"] is None:
            seen_null.add(pid)
            continue
        rating_rows[pid] = r
    if has_epoch is None:
        has_epoch = "model_epoch" in _history_columns(conn)

    def _games(y: int, col: str) -> tuple[dict[int, dict[int, int]], dict[int, int]]:
        fld: dict[int, dict[int, int]] = defaultdict(dict)
        for pid, pos, g in conn.execute(
                f"SELECT player_id, position, SUM({col}) FROM mlb_fielding_stats WHERE team_id=? AND year=? "
                f"AND position != 1 AND player_id IN ({marks}) GROUP BY player_id, position", [team_id, y, *ids]):
            fld[pid][pos] = g or 0
        bat = {r[0]: r[1] or 0 for r in conn.execute(
            f"SELECT player_id, SUM({col}) FROM mlb_batting_stats WHERE team_id=? AND year=? AND split_id=1 "
            f"AND player_id IN ({marks}) GROUP BY player_id", [team_id, y, *ids])}
        return fld, bat

    prior_fld, prior_bat = _games(year - 1, "g")      # the page's year-1 inputs (games, as it reads them)
    cur_fld, cur_bat = _games(year, "gs")             # the truth for slot match: games started
    primary = {pid: primary_position(cur_fld.get(pid, {}), cur_bat.get(pid, 0)) for pid in ids}

    by_pos: dict[str, list[dict[str, Any]]] = {}
    dropped = null_comp = excluded = 0
    unscored: set[int] = set()
    late_dates: list[str] = []
    epochs: dict[int, int] = defaultdict(int)
    for pid in ids:
        if roles.get(pid, 0) in (11, 12, 13):
            continue
        r = rating_rows.get(pid)
        if r is None:
            unscored.add(pid)
            if pid in seen_null:
                null_comp += 1
            else:
                dropped += 1
            continue
        row_epoch = (r["model_epoch"] or 0) if has_epoch else 0
        if row_epoch != epoch and not allow_mixed_epochs:
            unscored.add(pid)
            excluded += 1
            continue
        epochs[row_epoch] += 1
        if r["snapshot_date"] != snap:
            late_dates.append(r["snapshot_date"])
        fg, bg = prior_fld.get(pid) or None, prior_bat.get(pid, 0)
        base: dict[str, Any] = {k: r[k] for k in RATING_COLS}
        base.update(role=0, player_id=pid, name=str(pid))
        prim = primary_position(prior_fld.get(pid, {}), bg) or "DH"
        base["war_proj"] = _svc.chain_war_of_score(ctx, r["composite_score"], BUCKET_OF.get(prim, "1B"))
        if splits:  # as get_depth_chart builds them (web/team_queries.py)
            rd = dict(r)
            base["ovr_ops_plus"] = project_ops_plus(rd["cntct"], rd["gap"], rd["pow"], rd["eye"], ctx.ratings_scale)
            base["split_ops_plus"], base["ops_vs_l"], base["ops_vs_r"] = project_ops_plus_splits(rd, ctx.ratings_scale)
        yr1 = assign_diamond_positions(dict(base), fg, bg)
        base.update(dh_primary=any(p == "DH" and w >= 0.5 for p, w in yr1),
                    primary_pos=max(yr1, key=lambda x: x[1])[0] if yr1 else None)
        for pos, w in assign_diamond_positions(base, fg, bg):
            by_pos.setdefault(pos, []).append(dict(base, pos_weight=w, level_discount=1.0))
    return {"by_pos": by_pos, "actual": actual, "primary": primary, "traded": traded, "dropped": dropped,
            "late_snapshot": len(late_dates), "late_dates": late_dates, "null_composite": null_comp,
            "epoch_excluded": excluded, "epochs": dict(epochs), "unscored": frozenset(unscored)}


def _calibrated(ctx: Any) -> bool:
    return _svc.chain_war_of_score(ctx, 50, "SS") is not None


def open_read_only(league_dir: Path) -> sqlite3.Connection:
    """The league database, opened read-only (any write raises ``sqlite3.OperationalError``)."""
    conn = sqlite3.connect(f"file:{league_dir / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def run_league(league_dir: Path, include_leaky: bool = False, allow_mixed_epochs: bool = False) -> dict[str, Any]:
    """Score every usable team-season of one league; returns per-season rows plus totals."""
    conn = open_read_only(league_dir)
    try:
        ctx = load_evaluation_context(league_dir)
        starts, snaps, played = _season_starts(conn), _earliest_snapshots(conn), _season_games(conn)
        hist_cols = _history_columns(conn)
        splits = has_split_columns(conn, hist_cols)
        has_epoch = "model_epoch" in hist_cols
        stored_epoch = _store.stored_model_epoch(conn)
        calibrated = _calibrated(ctx)
        epoch = _svc.model_epoch()
        seasons: list[dict[str, Any]] = []
        totals = dict.fromkeys(COUNT_KEYS, 0)
        all_epochs: set[int] = set()
        per_team: dict[str, dict[str, int]] = {}
        for year in sorted(snaps):
            if year not in starts or year - 1 not in starts:
                continue
            skip = None
            if not calibrated:
                skip = "no run-space calibration"
            elif played[year] < 0.95 * played[year - 1]:
                skip = "season not finished"
            leaky = snaps[year] > starts[year]
            if skip is None and leaky and not include_leaky:
                skip = "leaky snapshot"
            if skip:
                seasons.append({"year": year, "snapshot": snaps[year], "skipped": skip})
                continue
            row: dict[str, Any] = {"year": year, "snapshot": snaps[year], "leaky": leaky, "epochs": {},
                                   "late_min": None, "late_max": None, **dict.fromkeys(COUNT_KEYS, 0)}
            for (tid,) in conn.execute(
                    "SELECT DISTINCT team_id FROM mlb_batting_stats WHERE year=? AND split_id=1", (year,)).fetchall():
                built = team_season_inputs(conn, ctx, tid, year, snaps[year], splits, first_game=starts[year],
                                           epoch=epoch, allow_mixed_epochs=allow_mixed_epochs, has_epoch=has_epoch)
                if built is None:
                    continue
                for k in ("dropped", "late_snapshot", "null_composite", "epoch_excluded"):
                    row[k] += built[k]
                    totals[k] += built[k]
                for e, n in built["epochs"].items():
                    row["epochs"][str(e)] = row["epochs"].get(str(e), 0) + n
                    all_epochs.add(e)
                for d in built["late_dates"]:
                    row["late_min"] = min(row["late_min"] or d, d)
                    row["late_max"] = max(row["late_max"] or d, d)
                if not built["by_pos"]:
                    continue
                res = allocate_playing_time(built["by_pos"], DEFAULT_TEAM_PA)
                backfill_dh(res, DEFAULT_TEAM_PA)
                s = score_team_season(res, built["actual"], built["primary"], built["traded"] | built["unscored"])
                s.update(team_seasons=1, traded=len(built["traded"]))
                for k in ("hitters", "within", "starters", "slot_hits", "team_seasons", "traded"):
                    row[k] += s[k]
                    totals[k] += s[k]
                per_team[f"{tid}:{year}"] = {k: s[k] for k in ("hitters", "within", "starters", "slot_hits")}
            seasons.append(row)
    finally:
        conn.close()
    return {"league": league_dir.name, "include_leaky": include_leaky, "splits": splits,
            "allow_mixed_epochs": allow_mixed_epochs, "current_epoch": epoch, "stored_epoch": stored_epoch,
            "epochs": sorted(all_epochs),
            "seasons": seasons, "totals": totals, "per_team": per_team}


def _pct(n: int, d: int) -> str:
    return f"{100.0 * n / d:.1f}%" if d else "n/a"


def _delta(n: int, d: int, bn: int, bd: int) -> str:
    return f"{100.0 * n / d - 100.0 * bn / bd:+.1f}" if d and bd else "n/a"


def format_report(rep: dict[str, Any], baseline: Optional[dict[str, Any]] = None) -> str:
    def line(label: str, t: dict[str, Any], b: Optional[dict[str, Any]] = None) -> str:
        extra = ""
        if b is not None:
            extra = (f"   (baseline {_pct(b['within'], b['hitters'])} / {_pct(b['slot_hits'], b['starters'])}; "
                     f"{_delta(t['within'], t['hitters'], b['within'], b['hitters'])} / "
                     f"{_delta(t['slot_hits'], t['starters'], b['slot_hits'], b['starters'])} pt)")
        counts = (f"{t.get('dropped', 0):>8}{t.get('late_snapshot', 0):>6}{t.get('null_composite', 0):>6}"
                  f"{t.get('epoch_excluded', 0):>7}{t.get('traded', 0):>8}")
        return (f"{label:<26}{t['team_seasons']:>6}{t['hitters']:>9}{_pct(t['within'], t['hitters']):>12}"
                f"{_pct(t['slot_hits'], t['starters']):>12}{counts}{extra}")

    out = [f"{rep['league']}: within-{WITHIN}-PA share and slot-match share",
           f"{'season':<26}{'teams':>6}{'hitters':>9}{'within_100':>12}{'slot_match':>12}"
           f"{'dropped':>8}{'late':>6}{'null':>6}{'epoch':>7}{'traded':>8}"]
    base_by_year = {s["year"]: s for s in (baseline or {}).get("seasons", []) if "skipped" not in s}
    for s in rep["seasons"]:
        if "skipped" in s:
            out.append(f"{s['year']:<26} skipped: {s['skipped']}")
            continue
        tag = f"{s['year']} ({s['snapshot']}{', leaky' if s['leaky'] else ''})"
        out.append(line(tag, s, base_by_year.get(s["year"])))
        mix = ", ".join(f"epoch {e}: {n}" for e, n in sorted(s.get("epochs", {}).items())) or "none"
        late = f"; late snapshots {s['late_min']} to {s['late_max']}" if s.get("late_min") else ""
        out.append(f"{'':<26}rows used by model epoch: {mix}{late}")
    out.append(line("total", rep["totals"], (baseline or {}).get("totals")))
    if baseline:
        old = baseline.get("per_team", {})
        changed = sum(1 for k, v in rep["per_team"].items() if old.get(k) != v)
        out.append(f"team-seasons changed vs baseline: {changed} of {len(rep['per_team'])}")
    if not rep["totals"]["team_seasons"]:
        why = ""
        if rep["totals"].get("epoch_excluded"):
            why = (f": {rep['totals']['epoch_excluded']} hitters were excluded because their ratings rows come from "
                   f"another model epoch than the current one ({rep.get('current_epoch')}); --allow-mixed-epochs "
                   f"scores them, mixing epochs")
        out.append(f"nothing scored{why}")
    out.append(f"dropped = hitters with no ratings snapshot by {LATE_DAYS} days after the first game; late = on "
               f"their own later snapshot; null = only rows without a composite; epoch = rows from another model "
               f"epoch, excluded; traded = batted for another team too. Traded and unrated hitters are left out of "
               f"within_100")
    out.append("mode: " + ("splits (split ratings from ratings_history)" if rep.get("splits") else
                           "WAR-only (no split ratings available)")
               + ("; mixed model epochs allowed" if rep.get("allow_mixed_epochs") else
                  f"; current model epoch {rep.get('current_epoch')} only"))
    out.append(f"epochs: code model epoch {rep.get('current_epoch')} (used for the exclusion); "
               f"stored evaluation epoch {rep.get('stored_epoch')}")
    out.append(TRIPWIRE)
    out.append("splits: " + ("built from ratings_history split ratings" if rep.get("splits") else
                             "not available point-in-time (ranking on WAR alone, no platoon floors)"))
    out.extend(f"limit: {x}" for x in LIMITS)
    return "\n".join(out)


def baseline_mismatch(rep: dict[str, Any], baseline: dict[str, Any]) -> Optional[str]:
    """Why ``baseline`` cannot be compared with ``rep``, or None."""
    for key in ("league", "include_leaky", "splits", "allow_mixed_epochs", "epochs"):
        if baseline.get(key) != rep.get(key):
            return f"baseline {key}={baseline.get(key)!r} does not match this run ({rep.get(key)!r})"
    return None


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").strip().split("\n\n")[0])
    ap.add_argument("--league-dir", required=True, type=Path, help="snapshot copy of a league directory")
    ap.add_argument("--include-leaky", action="store_true", help="also score seasons whose earliest snapshot is mid-season")
    ap.add_argument("--out", type=Path, help="write the report as JSON (a baseline for later runs)")
    ap.add_argument("--baseline", type=Path, help="JSON written by an earlier --out run; adds deltas")
    ap.add_argument("--allow-mixed-epochs", action="store_true",
                    help="also score ratings rows written under another model epoch (results mix epochs)")
    args = ap.parse_args(argv)
    if not (args.league_dir / "league.db").is_file():
        ap.error(f"{args.league_dir}/league.db not found")
    base = None
    if args.baseline:
        try:
            base = json.loads(args.baseline.read_text())
            if not isinstance(base, dict) or "totals" not in base:
                raise ValueError("not a report written by --out")
        except (OSError, ValueError) as exc:
            print(f"error: cannot read baseline {args.baseline}: {exc}", file=sys.stderr)
            return 2
    rep = run_league(args.league_dir, args.include_leaky, args.allow_mixed_epochs)
    if base is not None and (why := baseline_mismatch(rep, base)):
        print(f"error: {why}", file=sys.stderr)
        return 2
    print(format_report(rep, base))
    if args.out:
        args.out.write_text(json.dumps(rep, indent=1))
    return 0 if rep["totals"]["team_seasons"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
