#!/usr/bin/env python3
"""Potential revision across the draft boundary (research only; frozen data; step 4 decision 3, report only).

Players drafted in season Y are amateurs (PPL / eMLB Draft, vMLB College / HS) before that season's draft and
professionals after it. For each league and draft season with a snapshot before and after the draft, compare the change
of their potential ratings between the two snapshots with the change of professional prospects (drafted earlier, not
MLB-established) over the SAME two snapshots, at the same age. League-wide re-grades between the snapshots hit both groups
alike, so the difference is the level effect. Report only: nothing is tuned.

``ratings_history`` has no level column, so the draft class comes from ``players.draft_year`` and the snapshot pair is the
last snapshot before June of Y (pre-draft) and the first from the second half of August of Y on (post-draft), at most
until the next June. Age = age at the pre-draft snapshot. Pitchers: potential stuff, movement tool (HRA where the league
rates it, else movement), control. Hitters: potential contact, gap, power, eye, and the stored ceiling score (its scale
moved between model versions; both groups move with it, so the difference between them still reads).

    python3 scripts/research/draft_boundary_revision.py [--baseline baseline-s112]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import sqlite3
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pitcher_common as pc  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402

LEAGUES = ("ppl", "vmlb", "emlb")
ROOKIE_AB, ROOKIE_IP = 130, 50.0
BANDS = ((17, 19), (20, 22), (23, 25))
BIG = 5.0


def _age(dob: Optional[str], d: str) -> Optional[int]:
    if not dob:
        return None
    b, x = _dt.date.fromisoformat(dob[:10]), _dt.date.fromisoformat(d[:10])
    return x.year - b.year - ((x.month, x.day) < (b.month, b.day))


def _pairs(dates: Sequence[str]) -> list[tuple[int, str, str]]:
    """(season, pre-draft snapshot, post-draft snapshot): the last snapshot after the previous draft and before June of
    the season, and the first from mid-August of the season until the next June."""
    out = []
    for y in sorted({int(d[:4]) for d in dates}):
        pre = [d for d in dates if f"{y - 1}-08-15" <= d < f"{y}-06-01"]
        post = [d for d in dates if f"{y}-08-15" <= d < f"{y + 1}-06-01"]
        if pre and post:
            out.append((y, pre[-1], post[0]))
    return out


def run(lg: str, baseline: str) -> list[dict[str, Any]]:
    c = pc.conn_for(lg, baseline)
    c.row_factory = sqlite3.Row
    scale = pc.scale_for(lg, baseline)
    n = lambda v: norm_continuous(v, scale) if v is not None else None      # noqa: E731
    has_hra = c.execute("SELECT COUNT(*) FROM ratings_history WHERE pot_hra IS NOT NULL").fetchone()[0] > 0
    mv = "pot_hra" if has_hra else "pot_mov"
    dates = [r[0] for r in c.execute("SELECT DISTINCT snapshot_date FROM ratings_history ORDER BY 1")]
    players = {r["player_id"]: dict(r) for r in c.execute("SELECT player_id, date_of_birth, draft_year, pos, role FROM players")}
    ab: dict[int, dict[int, float]] = {}
    ip: dict[int, dict[int, float]] = {}
    for r in c.execute("SELECT player_id, year, SUM(ab) FROM batting_stats WHERE league_id IS NULL AND split_id=1 GROUP BY 1, 2"):
        ab.setdefault(r[0], {})[r[1]] = r[2] or 0
    for r in c.execute("SELECT player_id, year, SUM(outs) / 3.0 FROM pitching_stats WHERE league_id IS NULL AND split_id=1 GROUP BY 1, 2"):
        ip.setdefault(r[0], {})[r[1]] = r[2] or 0
    out = []
    for y, d0, d1 in _pairs(dates):
        snap = {}
        for d in (d0, d1):
            snap[d] = {r["player_id"]: dict(r) for r in c.execute(
                f"SELECT player_id, pot_stf, {mv} AS pot_mv, pot_ctrl, pot_cntct, pot_gap, pot_pow, pot_eye, ceiling_score "
                "FROM ratings_history WHERE snapshot_date = ?", (d,))}
        for pid in set(snap[d0]) & set(snap[d1]):
            p = players.get(pid)
            if not p or p["draft_year"] is None:
                continue
            age = _age(p["date_of_birth"], d0)
            if age is None or age > 25:
                continue
            if p["draft_year"] == y:
                group = "amateur -> pro"
            elif p["draft_year"] < y:
                if sum(v for yy, v in (ab.get(pid) or {}).items() if yy < y) >= ROOKIE_AB or \
                        sum(v for yy, v in (ip.get(pid) or {}).items() if yy < y) >= ROOKIE_IP:
                    continue
                group = "professional"
            else:
                continue
            pitcher = p["pos"] == 1 or p["role"] in (11, 12, 13)
            a, b = snap[d0][pid], snap[d1][pid]
            tools = ("pot_stf", "pot_mv", "pot_ctrl") if pitcher else ("pot_cntct", "pot_gap", "pot_pow", "pot_eye")
            ch = {}
            for t in tools:
                va, vb = n(a[t]), n(b[t])
                if va is not None and vb is not None:
                    ch[t] = vb - va
            if not pitcher and a["ceiling_score"] and b["ceiling_score"]:
                ch["ceiling"] = float(b["ceiling_score"] - a["ceiling_score"])
            if ch:
                out.append({"league": lg, "season": y, "pre": d0, "post": d1, "pitcher": pitcher, "group": group, "age": age,
                            "change": ch, "mv": "HRA" if has_hra else "movement"})
    return out


def _band(age: int) -> Optional[str]:
    for lo, hi in BANDS:
        if lo <= age <= hi:
            return f"{lo}-{hi}"
    return None


def report(rows: list[dict[str, Any]]) -> None:
    print("## Potential revision across the draft boundary\n")
    seasons = sorted({(r["league"], r["season"], r["pre"], r["post"]) for r in rows})
    print("Snapshot pairs used (pre-draft -> post-draft):\n")
    print("| league | draft season | pre-draft snapshot | post-draft snapshot | amateurs -> pro (pitchers / hitters) | professionals (pitchers / hitters) |")
    print("|---|---|---|---|---|---|")
    for lg, y, d0, d1 in seasons:
        sel = [r for r in rows if r["league"] == lg and r["season"] == y]
        cnt = lambda g, p: sum(1 for r in sel if r["group"] == g and r["pitcher"] == p)    # noqa: E731
        print(f"| {lg} | {y} | {d0} | {d1} | {cnt('amateur -> pro', True)} / {cnt('amateur -> pro', False)} | "
              f"{cnt('professional', True)} / {cnt('professional', False)} |")
    print("\nMean potential change between the two snapshots (20-80 points; ceiling in the stored score's points), and the share\n"
          "cut by 5 or more. Pooled over the league's draft seasons; age at the pre-draft snapshot. 'diff' = amateurs minus\n"
          "professionals of the same age (negative = amateurs cut more).\n")
    for pitcher, tools, label in ((True, ("pot_stf", "pot_mv", "pot_ctrl"), "pitchers"),
                                  (False, ("pot_cntct", "pot_gap", "pot_pow", "pot_eye", "ceiling"), "hitters")):
        print(f"### {label}\n")
        names = [{"pot_stf": "stuff", "pot_mv": "movement tool", "pot_ctrl": "control", "pot_cntct": "contact", "pot_gap": "gap",
                  "pot_pow": "power", "pot_eye": "eye", "ceiling": "ceiling score"}[t] for t in tools]
        print("| league | age | n amateur / pro | " + " | ".join(f"{nm}: amateur / pro / diff (cut >= 5: am / pro)" for nm in names) + " |")
        print("|---|---|---|" + "---|" * len(tools))
        for lg in LEAGUES:
            for lo, hi in BANDS:
                b = f"{lo}-{hi}"
                am = [r for r in rows if r["league"] == lg and r["pitcher"] == pitcher and r["group"] == "amateur -> pro" and _band(r["age"]) == b]
                pro = [r for r in rows if r["league"] == lg and r["pitcher"] == pitcher and r["group"] == "professional" and _band(r["age"]) == b]
                if len(am) < 10 or len(pro) < 10:
                    continue
                cells = []
                for t in tools:
                    va = [r["change"][t] for r in am if t in r["change"]]
                    vp = [r["change"][t] for r in pro if t in r["change"]]
                    if not va or not vp:
                        cells.append("-")
                        continue
                    ma, mp = sum(va) / len(va), sum(vp) / len(vp)
                    ca, cp = sum(v <= -BIG for v in va) / len(va), sum(v <= -BIG for v in vp) / len(vp)
                    cells.append(f"{ma:+.2f} / {mp:+.2f} / **{ma - mp:+.2f}** ({100 * ca:.0f} % / {100 * cp:.0f} %)")
                print(f"| {lg} | {b} | {len(am)} / {len(pro)} | " + " | ".join(cells) + " |")
        print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--baseline", default="baseline-s112")
    args = p.parse_args()
    rows: list[dict[str, Any]] = []
    for lg in LEAGUES:
        rows += run(lg, args.baseline)
    report(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
