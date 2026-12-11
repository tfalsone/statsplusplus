#!/usr/bin/env python3
"""Expected plate appearances and innings over ALL rostered player-seasons (finalization Phase 4, V-5 / playing time (b)). Read-only.

The model's run total is a 600-PA season (``facet_runs``) mapped to WAR by an anchor fitted on PA >= 300 hitters (see below) and a pitcher at the league's role innings
(the mean innings of starters with 10+ GS and relievers with 20+ IP, ``data.usage_factor``). Those are the innings of
players who played. This report asks what a player of a given ex-ante role and age is expected to play, zero and
injured seasons included.

Population (per league, completed seasons only; a season is complete when its most-played player reached 90 % of the
league's most-played season):

* tier = the player's PRIOR season line (ex ante): hitters by PA (regular 450+, part-time 250-449, bench 1-249);
  pitchers by usage (SP: GS >= half of G with 20+ IP; RP otherwise);
* a player with a prior-season line and no line in season Y but a line in a LATER season is a zero season (injured the
  whole year, or in the minors, or out of the game and back) and counts as 0 PA / 0 IP ("with zeros"); one with no later
  line left the game and is not counted. Rosters by season are not stored, so a zero season for a player who never
  returns is not observable; both columns are shown.

Columns: n (seasons with a line), z (bridged zero seasons), PA or IP per season as a share of the pricing basis, without
and with the zeros, and the share of seasons below 100 PA / 40 IP. A WAR shortfall equals the usage shortfall at equal
rate (``WAR = rate x playing time``); the covariance of rate and usage is not removed here.

Also: the projected-vs-record WAR gap of the arbitration sample (stored peak WAR / weighted MLB record), per group.

    python3 scripts/research/playing_time_report.py --data golden-arbc [--out F]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
BASE = REPO / "data" / "baselines"
LEAGUES = ("vmlb", "emlb", "ppl")
AGE_BANDS = ((0, 24, "<=24"), (25, 28, "25-28"), (29, 32, "29-32"), (33, 99, "33+"))
HITTER_BASIS_PA = 600.0


def _band(age: float) -> str:
    for lo, hi, name in AGE_BANDS:
        if lo <= age <= hi:
            return name
    return "?"


def _season_lines(conn: sqlite3.Connection) -> tuple[dict, dict]:
    bat: dict[int, dict[int, tuple[float, float, float]]] = defaultdict(dict)
    for pid, yr, pa, g, war in conn.execute(
            "SELECT player_id, year, SUM(pa), SUM(g), SUM(war) FROM mlb_batting_stats WHERE split_id = 1 GROUP BY player_id, year"):
        bat[int(pid)][int(yr)] = (float(pa or 0), float(g or 0), float(war or 0))
    pit: dict[int, dict[int, tuple[float, float, float, float]]] = defaultdict(dict)
    for pid, yr, outs, g, gs, war in conn.execute(
            "SELECT player_id, year, SUM(outs), SUM(g), SUM(gs), SUM((war + COALESCE(ra9war, war)) / 2.0) "
            "FROM mlb_pitching_stats WHERE split_id = 1 GROUP BY player_id, year"):
        pit[int(pid)][int(yr)] = (float(outs or 0) / 3.0, float(g or 0), float(gs or 0), float(war or 0))
    return bat, pit


def _complete_years(bat: dict) -> list[int]:
    top: dict[int, float] = defaultdict(float)
    for lines in bat.values():
        for y, (_, g, _) in lines.items():
            top[y] = max(top[y], g)
    if not top:
        return []
    ref = max(top.values())
    return sorted(y for y, g in top.items() if g >= 0.9 * ref)


def _cohorts(lines: dict, years: list[int], tier_of, usage_of, age_now: dict[int, int], cur_year: int):
    """{(tier, band): [(usage, zero?)...]} for season Y in ``years`` with Y-1 also observed."""
    out: dict[tuple[str, str], list[tuple[float, bool]]] = defaultdict(list)
    for pid, by_year in lines.items():
        if pid not in age_now:
            continue
        for y in years:
            prev = by_year.get(y - 1)
            if prev is None:
                continue
            tier = tier_of(prev)
            if tier is None:
                continue
            band = _band(age_now[pid] - (cur_year - y))
            cur = by_year.get(y)
            if cur is not None:
                out[(tier, band)].append((usage_of(cur), False))
            elif any(yy > y for yy in by_year):
                out[(tier, band)].append((0.0, True))
    return out


def _fmt_table(title: str, cohort, basis_of, low: float, tiers: tuple[str, ...]) -> list[str]:
    rows = ["| tier | age | n | z | usage / basis (played) | usage / basis (with zeros) | share < low | WAR lost with zeros |",
            "|---|---|---|---|---|---|---|---|"]
    for tier in tiers:
        allv: list[tuple[float, bool]] = []
        for _, _, band in AGE_BANDS:
            v = cohort.get((tier, band), [])
            allv += v
            if len(v) < 15:
                continue
            rows.append(_row(tier, band, v, basis_of(tier), low))
        if len(allv) >= 15:
            rows.append(_row(tier, "all", allv, basis_of(tier), low))
    return [f"\n**{title}**\n"] + rows


def _row(tier: str, band: str, v: list[tuple[float, bool]], basis: float, low: float) -> str:
    played = [x for x, z in v if not z]
    nz = sum(1 for _, z in v if z)
    if not played:
        return f"| {tier} | {band} | 0 | {nz} | | | | |"
    op = st.mean(played) / basis
    wz = sum(x for x, _ in v) / len(v) / basis
    lowshare = sum(1 for x, _ in v if x < low) / len(v)
    return (f"| {tier} | {band} | {len(played)} | {nz} | {op:.2f} | {wz:.2f} | {lowshare:.0%} | "
            f"{(1 - wz) * 100:.0f}% |")


def injured_now(conn: sqlite3.Connection) -> str:
    try:
        n, inj, dl = conn.execute(
            "SELECT COUNT(*), SUM(COALESCE(injury_is_injured,0)), AVG(COALESCE(dl_days_this_year,0)) "
            "FROM players WHERE level IN ('1', 1) AND COALESCE(free_agent,0) = 0").fetchone()
    except sqlite3.Error:
        return "unavailable"
    return f"{int(n or 0)} MLB-level players, {int(inj or 0)} injured now ({(inj or 0) / max(n or 1, 1):.0%}), mean DL days this season {dl or 0:.1f}"


def gap_table(lg: str, data: str) -> list[str]:
    import arb_award_check as aw
    rows = aw.rows_for(lg, data, "bucket")
    out = []
    for g in ("hitters", "SP", "RP"):
        rs = [r for r in rows if r["g"] == g and "proj" in r]
        if len(rs) >= 10:
            rec = st.mean(r["rec"] for r in rs)
            proj = st.mean(r["proj"] for r in rs)
            out.append(f"| {lg} | {g} (bucket) | {len(rs)} | {rec:.2f} | {proj:.2f} | {proj / rec if rec > 0 else float('nan'):.2f} |")
    for bkt in ("SP", "RP"):                                  # the same pitchers by the role they were used in
        for use in ("SP (usage)", "RP (usage)"):
            rs = [r for r in aw.rows_for(lg, data, "usage") if r.get("bkt") == bkt and r["g"] == use]
            if len(rs) >= 8:
                rec = st.mean(r["rec"] for r in rs)
                proj = st.mean(r["proj"] for r in rs)
                out.append(f"| {lg} | bucket {bkt}, used as {use[:2]} | {len(rs)} | {rec:.2f} | {proj:.2f} | {proj / rec if rec > 0 else float('nan'):.2f} |")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="golden-arbc")
    ap.add_argument("--out")
    ap.add_argument("--leagues", nargs="+", default=list(LEAGUES))
    a = ap.parse_args()
    out = [f"# Playing time over all rostered player-seasons ({a.data})\n"]
    gaps: list[str] = []
    for lg in a.leagues:
        d = BASE / a.data / lg
        conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
        state = json.loads((d / "config" / "state.json").read_text())
        cur_year = int(state["year"])
        from statsplusplus.data.usage_factor import measure
        meas = measure(conn, cur_year)
        ip_basis = {r: float(meas.get(r, {}).get("basis") or 1.0) for r in ("SP", "RP")}   # innings of the starters with 10+ GS / relievers with 20+ IP
        age_now = {int(r[0]): int(r[1]) for r in conn.execute("SELECT player_id, age FROM players WHERE age IS NOT NULL")}
        bat, pit = _season_lines(conn)
        years = [y for y in _complete_years(bat) if y < cur_year or lg == "ppl"]
        years = years[-8:]
        out.append(f"\n## {lg}\n\nSeasons {years[0]}-{years[-1]} ({len(years)}); pitcher basis IP: SP {ip_basis['SP']:.0f}, RP {ip_basis['RP']:.0f}; "
                   f"hitter basis {HITTER_BASIS_PA:.0f} PA. Now: {injured_now(conn)}.")
        two = {pid: ys for pid, ys in pit.items()}
        batters = {pid: {y: v for y, v in ys.items() if (two.get(pid, {}).get(y) or (0,))[0] < 20.0 and (two.get(pid, {}).get(y - 1) or (0,))[0] < 20.0}
                   for pid, ys in bat.items()}
        hc = _cohorts(batters, years,
                      lambda p: "regular 450+" if p[0] >= 450 else "part-time 250-449" if p[0] >= 250 else "bench 1-249" if p[0] >= 1 else None,
                      lambda c: c[0], age_now, cur_year)
        qual = [v[0] for ys in batters.values() for y, v in ys.items() if y in years and v[0] >= 300]
        last = [v[0] for ys in batters.values() for y, v in ys.items() if y == years[-1] and v[0] >= 300]
        out.append(f"\nThe hitter WAR anchor (``calibrate._calibrate_run_space``) maps 600-PA run totals to the realized WAR of PA >= 300 hitters of the latest season, "
                   f"so the stored hitter WAR is priced at their usage, not at 600 PA: PA >= 300 seasons average {st.mean(qual):.0f} PA = {st.mean(qual) / HITTER_BASIS_PA:.2f} of 600 "
                   f"(latest season {st.mean(last):.0f} = {st.mean(last) / HITTER_BASIS_PA:.2f}).")
        out += _fmt_table("Hitters (PA)", hc, lambda t: HITTER_BASIS_PA, 100.0,
                          ("regular 450+", "part-time 250-449", "bench 1-249"))
        pc = _cohorts(pit, years,
                      lambda p: ("SP" if p[2] >= 0.5 * p[1] and p[0] >= 20 else "RP") if p[0] >= 5 else None,
                      lambda c: c[0], age_now, cur_year)
        out += _fmt_table("Pitchers (IP)", pc, lambda t: ip_basis[t], 40.0, ("SP", "RP"))
        conn.close()
        if lg != "ppl":
            gaps += gap_table(lg, a.data)
    out += ["\n## Projected vs record WAR, arbitration sample (3-5 service years, one-year contract)\n",
            "| league | group | n | mean record WAR | mean stored peak WAR | projected : record |", "|---|---|---|---|---|---|"] + gaps
    text = "\n".join(out) + "\n"
    if a.out:
        Path(a.out).write_text(text)
        print("wrote", a.out)
    else:
        print(text)


if __name__ == "__main__":
    main()
