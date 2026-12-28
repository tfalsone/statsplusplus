#!/usr/bin/env python3
"""
depth_chart_pa_accuracy.py — How well does the depth-chart hitter allocator predict plate appearances?

Replays ``projections.allocate_playing_time`` (+ ``backfill_dh``) on past team-seasons and compares the
predicted PA per hitter with the PA he actually had (``mlb_batting_stats``). Read-only: the database is
opened ``mode=ro`` and nothing is written except the optional --out report.

Usage:
  python3 scripts/depth_chart_pa_accuracy.py --league-dir /tmp/snap/vmlb
  python3 scripts/depth_chart_pa_accuracy.py --league-dir /tmp/snap/vmlb --out before.json
  python3 scripts/depth_chart_pa_accuracy.py --league-dir /tmp/snap/vmlb --baseline before.json

Run it on a snapshot copy of a league (sqlite3 backup), never on the live data/ directory.

Inputs for season Y (what the depth chart would have known before opening day):
  * ratings: each hitter's row in the earliest ``ratings_history`` snapshot dated in Y. A snapshot dated
    after the season's first game is "leaky" (ratings already reflect games played) and is skipped unless
    --include-leaky is given; leaky seasons are labelled in the output.
  * positions: ``assign_diamond_positions`` from year Y-1 fielding and batting games (as the page does).
  * roster: the hitters who batted for the team in Y. This keeps in-season acquisitions and drops bench
    players who never batted, so absolute accuracy reads a little high; compare runs against each other,
    not against the 85% target in isolation.
  * seasons still in progress (fewer than 95% of the prior season's games played) are skipped.
  * strength: ``war_proj`` is the league's run-space chain WAR of the snapshot composite at the hitter's
    primary Y-1 position. Leagues without run-space calibration are skipped.

Metrics (hitters with predicted or actual PA of at least MIN_PA):
  * within_100: share of those hitters whose predicted PA is within 100 of actual.
  * slot_match: share of starters (the first entry at each position) whose slot is the position he
    played most that year (DH when his non-fielding games exceed any fielding position).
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
from statsplusplus.evaluation import service as _svc  # noqa: E402
from statsplusplus.projections import (  # noqa: E402
    DEFAULT_TEAM_PA, allocate_playing_time, assign_diamond_positions, backfill_dh)

MIN_PA = 50          # a hitter counts when predicted or actual PA reaches this
WITHIN = 100         # "accurate" means within this many PA
POS_NUM = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "LF", 8: "CF", 9: "RF", 10: "DH"}
BUCKET_OF = {"C": "C", "1B": "1B", "2B": "2B", "3B": "3B", "SS": "SS", "LF": "COF", "CF": "CF",
             "RF": "COF", "DH": "1B"}
RATING_COLS = ("c", "ss", "second_b", "third_b", "first_b", "lf", "cf", "rf")
FIELD_POSITIONS = ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH")


def primary_position(fielding_g: dict[int, int], bat_g: int) -> Optional[str]:
    """The position a hitter played most: a fielding position, or DH when his non-fielding games lead."""
    field = {POS_NUM[p]: g for p, g in fielding_g.items() if p in POS_NUM and p != 10 and g}
    dh_g = max((bat_g or 0) - sum(field.values()), 0)
    best = max(field.items(), key=lambda kv: kv[1], default=None)
    if best is None:
        return "DH" if dh_g > 0 else None
    return "DH" if dh_g > best[1] else best[0]


def score_team_season(pos_result: dict[str, list[dict[str, Any]]], actual_pa: dict[int, int],
                      primary: dict[int, Optional[str]]) -> dict[str, int]:
    """Counts for one team-season from an allocator result.

    Returns hitters / within (PA accuracy) and starters / slot_hits (slot accuracy).
    """
    predicted: dict[int, float] = defaultdict(float)
    for entries in pos_result.values():
        for e in entries:
            predicted[e["player_id"]] += e.get("pa", 0)
    hitters = within = 0
    for pid in set(predicted) | set(actual_pa):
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


def _season_starts(conn: sqlite3.Connection) -> dict[int, str]:
    return {int(y): d for y, d in conn.execute(
        "SELECT substr(date, 1, 4), MIN(date) FROM games WHERE game_type = 0 OR game_type IS NULL GROUP BY 1")
        if y and y.isdigit()}


def _season_games(conn: sqlite3.Connection) -> dict[int, int]:
    return {int(y): n for y, n in conn.execute(
        "SELECT substr(date, 1, 4), COUNT(*) FROM games WHERE game_type = 0 OR game_type IS NULL GROUP BY 1")
        if y and y.isdigit()}


def _earliest_snapshots(conn: sqlite3.Connection) -> dict[int, str]:
    return {int(y): d for y, d in conn.execute(
        "SELECT substr(snapshot_date, 1, 4), MIN(snapshot_date) FROM ratings_history GROUP BY 1")}


def _team_season_inputs(conn, ctx, team_id, year, snap):
    """(players_by_pos, actual_pa, primary) for one team-season, or None when no hitter qualifies."""
    batters = conn.execute(
        "SELECT player_id, SUM(pa) pa FROM mlb_batting_stats WHERE team_id=? AND year=? AND split_id=1 "
        "GROUP BY player_id HAVING SUM(pa) > 0", (team_id, year)).fetchall()
    ids = [r[0] for r in batters]
    if not ids:
        return None
    actual = {r[0]: int(r[1]) for r in batters}
    marks = ",".join("?" * len(ids))
    roles = {r[0]: r[1] for r in conn.execute(f"SELECT player_id, role FROM players WHERE player_id IN ({marks})", ids)}
    rating_rows = {r["player_id"]: r for r in conn.execute(
        f"SELECT * FROM ratings_history WHERE snapshot_date=? AND player_id IN ({marks})", [snap, *ids])}

    def _games(y, pids):
        fld: dict[int, dict[int, int]] = defaultdict(dict)
        for pid, pos, g in conn.execute(
                f"SELECT player_id, position, SUM(g) FROM mlb_fielding_stats WHERE team_id=? AND year=? "
                f"AND position != 1 AND player_id IN ({marks}) GROUP BY player_id, position", [team_id, y, *pids]):
            fld[pid][pos] = g
        bat = {r[0]: r[1] or 0 for r in conn.execute(
            f"SELECT player_id, SUM(g) FROM mlb_batting_stats WHERE team_id=? AND year=? AND split_id=1 "
            f"AND player_id IN ({marks}) GROUP BY player_id", [team_id, y, *pids])}
        return fld, bat

    prior_fld, prior_bat = _games(year - 1, ids)
    cur_fld, cur_bat = _games(year, ids)
    primary = {pid: primary_position(cur_fld.get(pid, {}), cur_bat.get(pid, 0)) for pid in ids}

    players_by_pos: dict[str, list[dict[str, Any]]] = {}
    for pid in ids:
        r = rating_rows.get(pid)
        if r is None or roles.get(pid, 0) in (11, 12, 13) or r["composite_score"] is None:
            continue
        fg, bg = prior_fld.get(pid) or None, prior_bat.get(pid, 0)
        base = {k: r[k] for k in RATING_COLS}
        base.update(role=0, player_id=pid, name=str(pid))
        prim = primary_position(prior_fld.get(pid, {}), bg) or "DH"
        war = _svc.chain_war_of_score(ctx, r["composite_score"], BUCKET_OF.get(prim, "1B"))
        if war is None:
            return "uncalibrated"
        base["war_proj"] = war
        yr1 = assign_diamond_positions(dict(base), fg, bg)
        base.update(dh_primary=any(p == "DH" and w >= 0.5 for p, w in yr1),
                    primary_pos=max(yr1, key=lambda x: x[1])[0] if yr1 else None)
        for pos, w in assign_diamond_positions(base, fg, bg):
            players_by_pos.setdefault(pos, []).append(dict(base, pos_weight=w, level_discount=1.0))
    if not players_by_pos:
        return None
    return players_by_pos, actual, primary


def run_league(league_dir: Path, include_leaky: bool = False) -> dict[str, Any]:
    """Score every usable team-season of one league; returns per-season rows plus totals."""
    conn = sqlite3.connect(f"file:{league_dir / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    ctx = load_evaluation_context(league_dir)
    starts, snaps, played = _season_starts(conn), _earliest_snapshots(conn), _season_games(conn)
    seasons: list[dict[str, Any]] = []
    totals = {"hitters": 0, "within": 0, "starters": 0, "slot_hits": 0, "team_seasons": 0}
    per_team: dict[str, dict[str, int]] = {}
    for year in sorted(snaps):
        if year not in starts or year - 1 not in starts:
            continue
        if played[year] < 0.95 * played[year - 1]:
            seasons.append({"year": year, "snapshot": snaps[year], "skipped": "season not finished"})
            continue
        leaky = snaps[year] > starts[year]
        if leaky and not include_leaky:
            seasons.append({"year": year, "snapshot": snaps[year], "skipped": "leaky snapshot"})
            continue
        row = {"year": year, "snapshot": snaps[year], "leaky": leaky, "hitters": 0, "within": 0,
               "starters": 0, "slot_hits": 0, "team_seasons": 0}
        for (tid,) in conn.execute("SELECT DISTINCT team_id FROM mlb_batting_stats WHERE year=? AND split_id=1", (year,)).fetchall():
            built = _team_season_inputs(conn, ctx, tid, year, snaps[year])
            if built is None:
                continue
            if built == "uncalibrated":
                seasons.append({"year": year, "skipped": "no run-space calibration"})
                return {"league": league_dir.name, "seasons": seasons, "totals": totals, "per_team": per_team}
            by_pos, actual, primary = built
            res = allocate_playing_time(by_pos, DEFAULT_TEAM_PA)
            backfill_dh(res, DEFAULT_TEAM_PA)
            s = score_team_season(res, actual, primary)
            for k, v in s.items():
                row[k] += v
                totals[k] += v
            row["team_seasons"] += 1
            totals["team_seasons"] += 1
            per_team[f"{tid}:{year}"] = s
        seasons.append(row)
    return {"league": league_dir.name, "seasons": seasons, "totals": totals, "per_team": per_team}


def _pct(n: int, d: int) -> float:
    return round(100.0 * n / d, 1) if d else 0.0


def format_report(rep: dict[str, Any], baseline: Optional[dict[str, Any]] = None) -> str:
    def line(label, t, b=None):
        w, s = _pct(t["within"], t["hitters"]), _pct(t["slot_hits"], t["starters"])
        extra = ""
        if b is not None:
            bw, bs = _pct(b["within"], b["hitters"]), _pct(b["slot_hits"], b["starters"])
            extra = f"   (baseline {bw}% / {bs}%; {w - bw:+.1f} / {s - bs:+.1f} pt)"
        return f"{label:<22}{t['team_seasons']:>6}{t['hitters']:>9}{w:>13}%{s:>11}%{extra}"

    out = [f"{rep['league']}: within-{WITHIN}-PA share and slot-match share",
           f"{'season':<22}{'teams':>6}{'hitters':>9}{'within_100':>14}{'slot_match':>12}"]
    base_by_year = {s["year"]: s for s in (baseline or {}).get("seasons", []) if "skipped" not in s}
    for s in rep["seasons"]:
        if "skipped" in s:
            out.append(f"{s['year']:<22} skipped: {s['skipped']}")
            continue
        tag = f"{s['year']} ({s['snapshot']}{', leaky' if s['leaky'] else ''})"
        out.append(line(tag, s, base_by_year.get(s["year"])))
    out.append(line("total", rep["totals"], (baseline or {}).get("totals")))
    if baseline:
        old = baseline.get("per_team", {})
        changed = sum(1 for k, v in rep["per_team"].items() if old.get(k) != v)
        out.append(f"team-seasons changed vs baseline: {changed} of {len(rep['per_team'])}")
    return "\n".join(out)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--league-dir", required=True, type=Path, help="snapshot copy of a league directory")
    ap.add_argument("--include-leaky", action="store_true", help="also score seasons whose earliest snapshot is mid-season")
    ap.add_argument("--out", type=Path, help="write the report as JSON (a baseline for later runs)")
    ap.add_argument("--baseline", type=Path, help="JSON written by an earlier --out run; adds deltas")
    args = ap.parse_args(argv)
    if not (args.league_dir / "league.db").is_file():
        ap.error(f"{args.league_dir}/league.db not found")
    rep = run_league(args.league_dir, args.include_leaky)
    base = json.loads(args.baseline.read_text()) if args.baseline else None
    print(format_report(rep, base))
    if args.out:
        args.out.write_text(json.dumps(rep, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
