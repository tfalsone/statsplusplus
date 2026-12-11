#!/usr/bin/env python3
"""Pitcher evaluation step 9: the final report (V-P and V-5; research only, reads evaluated frozen copies).

``--old`` is the copy evaluated by the code before the pitcher evaluation changed any output (golden-pe5o: the commit
before step 4; steps 1-3 changed no output), ``--new`` the final one.

    vp     V-P: tier counts, largest FV moves, relievers (RP FV distribution, Bust % / Star %, named closers), TB / CHC /
           ANA spot checks, invariants (FV non-decreasing in each tool, no FV above the ceiling grade), and the hitter :
           pitcher ratio at equal FV with the surplus split (the step 4 and step 5 report tables, before -> after)
    v5     V-5 (report only): per-FV-tier mean prospect surplus and Star % for pitchers and hitters against the FanGraphs
           tiers (Clemens 2026, outcome-distribution design §12), with the surplus also at an $8M/WAR scale

    python3 scripts/research/pitcher_step9_report.py vp|v5|all [--old golden-pe5o] [--new golden-pe14n]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import pitcher_step4_report as r4  # noqa: E402
import pitcher_step5_report as r5  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
# FanGraphs (Clemens, July 2026), per FV tier: (hitter surplus $M, hitter star odds, pitcher surplus $M, pitcher star odds).
FG = {60: (82.0, .33, 70.0, .21), 55: (55.0, .175, 45.0, .07), 50: (45.0, .135, 33.5, .07), 45: (14.5, .035, 9.5, .015),
      40: (5.5, .008, 4.0, .004)}
FG_DPW = 8.0          # $M per WAR the FanGraphs surplus is read at for the scaled column (theirs is nonlinear, ~7-13)


def v5(new: str) -> None:
    print("## V-5: prospect surplus per FV tier vs FanGraphs (report only)\n")
    print("Star = our P(peak >= FV-60 WAR); FanGraphs' star = two or more 4+ WAR seasons in team control (a different "
          "event, directional only). Scaled = our surplus x 8 / the league's $/WAR. FanGraphs tier 60 compared with our "
          "60+, tier 40 with our <= 40.\n")
    print("| league ($/WAR) | FV | pitchers n | pitcher surplus $M (scaled) | FG pitcher $M | pitcher Star % | FG pitcher star "
          "| hitters n | hitter surplus $M (scaled) | FG hitter $M | pitcher : hitter (FG) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for lg in LEAGUES:
        d = eb.BASE / new / lg
        dpw = float(load_evaluation_context(d).dollars_per_war) / 1e6
        c = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
        rows = c.execute("SELECT bucket, fv, surplus, star_pct FROM evaluated_player WHERE fv IS NOT NULL "
                         "AND level != 'MLB'").fetchall()
        c.close()
        for t in (60, 55, 50, 45, 40):
            def sel(pit: bool) -> list[tuple]:
                return [r for r in rows if (r[0] in ("SP", "RP")) == pit
                        and (r[1] >= 60 if t == 60 else r[1] <= 40 if t == 40 else r[1] == t)]
            p, h = sel(True), sel(False)
            ps = sum((r[2] or 0) for r in p) / len(p) / 1e6 if p else None
            hs = sum((r[2] or 0) for r in h) / len(h) / 1e6 if h else None
            st = [r[3] for r in p if r[3] is not None]
            fg = FG[t]
            ratio = f"{ps / hs:.2f}" if ps is not None and hs else "-"
            print(f"| {lg} (${dpw:.2f}M) | {t if t not in (60, 40) else ('60+' if t == 60 else '<=40')} | {len(p)} | "
                  f"{'-' if ps is None else f'{ps:.2f} ({ps * FG_DPW / dpw:.1f})'} | {fg[2]:.1f} | "
                  f"{'-' if not st else f'{sum(st) / len(st):.1f}'} | {fg[3] * 100:.1f} | {len(h)} | "
                  f"{'-' if hs is None else f'{hs:.2f} ({hs * FG_DPW / dpw:.1f})'} | {fg[0]:.1f} | "
                  f"{ratio} ({fg[2] / fg[0]:.2f}) |")
    print()


def vp(old: str, new: str) -> None:
    print(f"# V-P: {old} -> {new}\n")
    Ls4 = {lg: r4.League(lg, old, new) for lg in LEAGUES}
    for fn in (r4.t_tiers, r4.t_moves, r4.t_relievers, r4.t_spot, r4.t_invariants):
        fn(Ls4)
    r5.t_ratio(Ls4)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["vp", "v5", "all"])
    p.add_argument("--old", default="golden-pe5o")
    p.add_argument("--new", default="golden-pe14n")
    a = p.parse_args()
    if a.cmd in ("vp", "all"):
        vp(a.old, a.new)
    if a.cmd in ("v5", "all"):
        v5(a.new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
