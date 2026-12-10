#!/usr/bin/env python3
"""Checkpoint scorecard with season-level scoring of established players (report only; finalization STATUS 4b Step 1).

``scorecard_score.py`` unchanged except for the established-player section: every realized WAR (old and new engine, every
league, role and the scored season) is multiplied by L(ref) / L(scored season) as defined in STATUS 3uu
(``aging_gate2.league_levels`` / ``season_factor``: L for hitters = 600 x sum batting WAR / sum PA, for pitchers = 9 x sum
blended pitching WAR / sum IP, over every MLB line of the season in the later frozen copy; ref = the as-of copy's state year - 1:
vMLB 2032, PPL 1952, eMLB 2032). The factor applies after the eMLB partial-season rescale. The section adds, per league and role,
the paired bootstrap 90 % CI of R²(new) - R²(old) (``aging_gate2.r2_diff_ci``, 1000 draws over players) and the pass-rule
reading (new >= old - .02 on the point; the CI shown beside it). Everything else in the report (prospects, calibration,
consistency, splits) is the unmodified ``scorecard_score.py`` output.

    python3 scripts/research/gate4b_score.py --new gate4basof --out F
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aging_gate2 as ag  # noqa: E402
import scorecard_score as ss  # noqa: E402

REF = {"vmlb": 2032, "ppl": 1952, "emlb": 2032}
_orig_rows = ss.established_rows
_orig_section = ss.section_established
_lev: dict[str, dict[tuple[str, int], float]] = {}


def _league_of(L: Any) -> str:
    for lg, cfg in ss.CFG.items():
        if cfg is L.cfg:
            return lg
    raise KeyError("league config not found")


def established_rows(L: Any) -> list[dict[str, Any]]:
    lg = _league_of(L)
    if lg not in _lev:
        _lev[lg] = ag.league_levels(lg)
    rows = _orig_rows(L)
    for r in rows:
        fac = ag.season_factor(_lev[lg], REF[lg], int(L.cfg["out_year"]), r["role"])
        r["actual_raw"] = r["actual"]
        r["actual"] = r["actual"] * fac
        r["factor"] = fac
    return rows


def section_established(Ls: dict[str, Any], rows: dict[str, list[dict[str, Any]]], w: list[str]) -> None:
    _orig_section(Ls, rows, w)
    w.append("\nSeason-level scoring (STATUS 3uu, 4b): every Actual above is realized WAR x L(ref) / L(scored season).\n")
    w.append("| league | scored season | ref | factor hitters | factor pitchers |")
    w.append("|---|---|---|---|---|")
    for lg in rows:
        cfg = ss.CFG[lg]
        y = int(cfg["out_year"])
        w.append(f"| {lg} | {y} | {REF[lg]} | {ag.season_factor(_lev[lg], REF[lg], y, 'H'):.3f} | "
                 f"{ag.season_factor(_lev[lg], REF[lg], y, 'SP'):.3f} |")
    w.append("\nR² new - old with its paired bootstrap 90 % CI (1000 draws over players), season-level scoring.\n")
    w.append("| league | role | n | R² old | R² new | new - old [90 %] | point within .02 | CI includes -.02 |")
    w.append("|---|---|---|---|---|---|---|---|")
    for lg, rs in rows.items():
        for k, role in enumerate(("H", "SP", "RP")):
            sel = [r for r in rs if r["role"] == role]
            if len(sel) < 15:
                continue
            pr = [(r["actual"], [r["old"], r["new"]]) for r in sel]
            d, lo, hi = ag.r2_diff_ci(pr, 1, seed=1000 + k + 10 * len(lg))
            y = [r["actual"] for r in sel]
            w.append(f"| {lg} | {role} | {len(sel)} | {ss.r2([r['old'] for r in sel], y):.3f} | {ss.r2([r['new'] for r in sel], y):.3f} | "
                     f"{d:+.3f} [{lo:+.3f}, {hi:+.3f}] | {'yes' if d >= -0.02 else 'NO'} | {'yes' if lo <= -0.02 <= hi else 'no'} |")


ss.established_rows = established_rows
ss.section_established = section_established

if __name__ == "__main__":
    ss.main()
