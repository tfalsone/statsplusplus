#!/usr/bin/env python3
"""Eye-test file for a hitter model change: old vs new per player (report only; STATUS 3ff Step 3).

Reads two evaluated golden copies (``--old``, ``--new``; ``mode=ro``) through ``evaluation_store`` (the organization from
``players``) and writes one plain markdown file (default ``<new>/eye_test.md``) with, per league:

1. My organization's top 10 hitter prospects (``my_team_id`` in the copy's ``state.json``; vMLB only unless ``--my-org-all``)
   plus the named players.
2. The top 20 hitter prospects (old rank and new rank, the prospect ranking key over all prospects).
3. Every old FV 50+ hitter prospect whose rounded FV falls a full tier (5) or more.
4. The 10 largest fv_continuous risers.

Hitter prospect: stat confidence < .5, age <= 25, FV graded, not SP/RP. One line per player.

    python3 scripts/research/eye_test.py --old golden-pos-H2 --new golden-hp3
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.db import ORG_ID_SQL  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB"))
NAMES = ("Chad Nance", "Rusty Davis", "Noel Rosner", "Joe Read", "Kevin Mead", "Victor Vallejos", "Jim Musser")
HEAD = ("| name | age | level | position | current / potential | FV | fv_continuous | If it works | Star % | Bust % | "
        "peak_war | surplus $M |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
HEAD_RANK = ("| old rank | new rank | name | age | level | position | current / potential | FV | fv_continuous | If it works | "
             "Star % | Bust % | peak_war | surplus $M |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")


def _load(tag: str, lg: str) -> tuple[dict[int, dict[str, Any]], dict[int, int], int | None]:
    d = BASE / tag / lg
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    recs = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    org = {int(a): int(b) for a, b in conn.execute(f"SELECT p.player_id, {ORG_ID_SQL} FROM players p") if b is not None}
    conn.close()
    try:
        my = int(json.loads((d / "config" / "state.json").read_text())["my_team_id"])
    except (OSError, KeyError, ValueError):
        my = None
    return recs, org, my


def _prospect(r: dict[str, Any]) -> bool:
    return (r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25)


def _hitter(r: dict[str, Any]) -> bool:
    return _prospect(r) and r["bucket"] not in ("SP", "RP")


def _ranks(recs: dict[int, dict[str, Any]]) -> dict[int, int]:
    pros = sorted((r for r in recs.values() if _prospect(r)),
                  key=lambda r: store.prospect_rank_key(r["fv_continuous"], r["peak_war"]))
    return {int(r["player_id"]): i + 1 for i, r in enumerate(pros)}


def _pair(a: Any, b: Any, fmt: str = "{}") -> str:
    fa = "-" if a is None else fmt.format(a)
    fb = "-" if b is None else fmt.format(b)
    return fa if fa == fb else f"{fa} → {fb}"


def _with_arm(head: str) -> str:
    """A table header with the arm's column block appended."""
    top, sep = head.split("\n")
    return top + " arm fv_continuous | arm FV | arm Star % |\n" + sep + "---|---|---|"


def _cells(x: dict[str, Any] | None, y: dict[str, Any], arm: Optional[dict[str, Any]] = None, with_arm: bool = False) -> str:
    base = _cells_base(x, y)
    if not with_arm:
        return base
    if arm is None:
        return base + " | - | - | -"
    return base + f" | {float(arm['fv_continuous'] or 0):.1f} | {arm['fv']} | " + ("-" if arm["star_pct"] is None else
                                                                                     f"{arm['star_pct']:.1f}")


def _cells_base(x: dict[str, Any] | None, y: dict[str, Any]) -> str:
    o = x or {}
    return " | ".join((
        str(y["name"]), str(y["age"]), str(y["level"]), str(y["bucket"]),
        _pair(f"{o['composite']} / {o['ceiling']}" if o else None, f"{y['composite']} / {y['ceiling']}"),
        _pair(o.get("fv"), y["fv"]),
        _pair(o.get("fv_continuous"), y["fv_continuous"], "{:.1f}"),
        _pair(o.get("fv_if_works"), y["fv_if_works"], "{:.1f}"),
        _pair(o.get("star_pct"), y["star_pct"], "{:.1f}"),
        _pair(o.get("bust_pct"), y["bust_pct"], "{:.1f}"),
        _pair(o.get("peak_war"), y["peak_war"], "{:.2f}"),
        _pair(None if o.get("surplus") is None else o["surplus"] / 1e6,
              None if y["surplus"] is None else y["surplus"] / 1e6, "{:.1f}"),
    ))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--out")
    ap.add_argument("--my-org-all", action="store_true", help="my-organization section in every league, not vMLB only")
    ap.add_argument("--ceilings", type=int, default=None,
                    help="add a 'highest ceilings' section: prospects with potential at or above this")
    ap.add_argument("--arm", default=None, help="a second new copy whose fv_continuous / FV / Star % are shown as extra columns")
    a = ap.parse_args()
    out_path = Path(a.out) if a.out else BASE / a.new / "eye_test.md"
    out = [f"# Eye test: {a.old} (old) → {a.new} (new)" + (f"; arm columns from {a.arm}" if a.arm else ""), "",
           "Hitter prospects. A cell shows old → new; one value means unchanged. Rank = prospect ranking over all prospects."
           + (" The last three columns are the arm's values." if a.arm else ""), ""]
    head = _with_arm(HEAD) if a.arm else HEAD
    head_rank = _with_arm(HEAD_RANK) if a.arm else HEAD_RANK
    for lg, label in LEAGUES:
        old, _, _ = _load(a.old, lg)
        new, org, my = _load(a.new, lg)
        armr = _load(a.arm, lg)[0] if a.arm else None
        ro, rn = _ranks(old), _ranks(new)

        def cells(x: Optional[dict[str, Any]], y: dict[str, Any]) -> str:
            return _cells(x, y, armr.get(int(y["player_id"])) if armr is not None else None, armr is not None)
        out += [f"## {label}", ""]
        if my is not None and (lg == "vmlb" or a.my_org_all):
            mine = sorted((p for p, r in new.items() if _hitter(r) and org.get(p) == my), key=lambda p: rn.get(p, 10**6))[:10]
            named = [p for p, r in new.items() if r["name"] in NAMES and p not in mine]
            out += [f"### My organization (team {my}): top 10 hitter prospects, then the named players", "", head]
            out += [f"| {cells(old.get(p), new[p])} |" for p in mine + named]
            out.append("")
        hit_new = sorted((p for p, r in new.items() if _hitter(r)), key=lambda p: rn[p])
        hit_old = sorted((p for p, r in old.items() if _hitter(r)), key=lambda p: ro[p])
        top = list(dict.fromkeys(hit_new[:20] + hit_old[:20]))
        top.sort(key=lambda p: (rn.get(p, 10**6), ro.get(p, 10**6)))
        out += ["### Top 20 hitter prospects (new top 20, plus any old top 20 who left it)", "", head_rank]
        for p in top:
            if p not in new:
                continue
            out.append(f"| {ro.get(p, '-')} | {rn.get(p, '-')} | {cells(old.get(p), new[p])} |")
        out.append("")
        drops = sorted((p for p, r in old.items() if _hitter(r) and r["fv"] >= 50 and p in new
                        and (new[p]["fv"] or 0) <= r["fv"] - 5), key=lambda p: ro[p])
        n50 = sum(1 for r in old.values() if _hitter(r) and r["fv"] >= 50)
        out += [f"### FV 50+ hitter prospects who drop a full tier: {len(drops)} of {n50}", ""]
        if drops:
            out += [head_rank] + [f"| {ro.get(p, '-')} | {rn.get(p, '-')} | {cells(old[p], new[p])} |" for p in drops]
        out.append("")
        common = [p for p in new if _hitter(new[p]) and p in old and old[p]["fv_continuous"] is not None]
        rise = sorted(common, key=lambda p: -((new[p]["fv_continuous"] or 0) - (old[p]["fv_continuous"] or 0)))[:10]
        out += ["### The 10 largest risers", "", head_rank]
        out += [f"| {ro.get(p, '-')} | {rn.get(p, '-')} | {cells(old[p], new[p])} |" for p in rise]
        out.append("")
        if a.ceilings is not None:
            hi = sorted((p for p, r in new.items() if _prospect(r) and (r["ceiling"] or 0) >= a.ceilings),
                        key=lambda p: (-(new[p]["ceiling"] or 0), rn.get(p, 10**6)))
            out += [f"### Highest ceilings: prospects with potential {a.ceilings}+ (hitters and pitchers): {len(hi)}", "",
                    head_rank]
            out += [f"| {ro.get(p, '-')} | {rn.get(p, '-')} | {cells(old.get(p), new[p])} |" for p in hi]
            out.append("")
        below = [p for p, r in new.items() if _prospect(r) and r["fv_if_works"] is not None
                 and float(r["fv_if_works"]) < float(r["fv_continuous"] or 0) - 0.005]
        out += [f"If it works check: prospects (hitters and pitchers) whose If it works is below fv_continuous: {len(below)}.", ""]
    out_path.write_text("\n".join(out) + "\n")
    print(out_path)


if __name__ == "__main__":
    main()
