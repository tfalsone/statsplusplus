#!/usr/bin/env python3
"""Usage and mapping gate on the checkpoint scorecard, raw and shift-adjusted (Phase 4; research only, read-only).

Scores the value path's year-one WAR of several runs of the new engine on the as-of frozen leagues (``--runs``, directories under
``data/baselines/scorecard``; the first is the reference) against the scored season's actual WAR, in the scorecard's two populations
(``scorecard_usage_gate``): section 1, established players (hitters >= 130 PA / pitchers >= 30 IP in the scored season), and
section 1b, every MLB-level player with a projection, zero seasons included.

Shift-adjusted numbers. The scored season has a league-wide level of its own that no projection built on earlier seasons can know
(PPL 1953 is a high-scoring year). The shift is measured, by role, as the change in the league's realized WAR per unit of playing
time between the season before the scored one (the as-of season) and the scored season, over every player-season of the role
that clears the qualification line in that season (hitters 300+ PA; starters and relievers by usage, 40+ IP; the partial eMLB
season keeps its share of the season on the line). One value per league and role, the same for every run. Each player's
actual WAR is then reduced by shift x his own playing time (the scored season's PA or IP, rescaled the way ``actual`` is), and bias
and R^2 are recomputed on that. Raw numbers are printed beside. It is a measure of what the season did to everyone, not a fit:
nothing here depends on the run being scored.

Gate (set by Thomas before the run): the trial runs must pass on the shift-adjusted numbers in every league, PPL included: bias
toward 0 (|adjusted bias| not above the reference's) and R^2 not worse than -.01 against the reference.

    python3 scripts/research/scorecard_shift_gate.py --runs new11 new12 new13 --out data/baselines/scorecard/gate_shift.md
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard_score as ss  # noqa: E402
import scorecard_usage_gate as ug  # noqa: E402


def level(L: Any, year: int, role: str, frac: float) -> tuple[float, int]:
    """Realized WAR per PA (hitters) or per IP (starters / relievers by usage) of the role's qualified player-seasons in ``year``."""
    war = use = 0.0
    n = 0
    if role == "H":
        pit_ip = {pid: ys.get(year, {}).get("ip", 0.0) for pid, ys in L.o_lines["pit"].items()}
        for pid, ys in L.o_lines["bat"].items():
            ln = ys.get(year)
            if ln and ln["pa"] >= 300.0 * (frac if year == L.cfg["out_year"] else 1.0) and pit_ip.get(pid, 0.0) < 20.0:
                war, use, n = war + ln["war"], use + ln["pa"], n + 1
    else:
        for pid, ys in L.o_lines["pit"].items():
            ln = ys.get(year)
            if not ln or ln["g"] <= 0 or ln["ip"] < 40.0 * (frac if year == L.cfg["out_year"] else 1.0):
                continue
            if ("SP" if ln["gs"] / ln["g"] >= 0.5 else "RP") == role:
                war, use, n = war + ln["war"], use + ln["ip"], n + 1
    return (war / use if use else float("nan")), n


def usage_of(L: Any, pid: int, role: str, frac: float) -> float:
    """The playing time ``actual`` is measured on: PA or IP of the scored season (eMLB: rescaled like ``actual``)."""
    scaled = L.cfg["scaled"]
    key = "bat" if role == "H" else "pit"
    ln = L.o_lines[key].get(pid, {}).get(L.cfg["out_year"])
    if not ln:
        return 0.0
    if role == "H":
        return ss.FULL_PA if scaled else float(ln["pa"])
    return ss.FULL_IP[role] if scaled else float(ln["ip"])


def rows_for(L: Any, tag: str, lg: str, frac: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    ev, proj = ug._load(tag, lg)
    L.ev["new"], L.proj["new"] = ev, proj
    est = [{"pid": r["pid"], "role": r["role"], "actual": r["actual"], "p": r["new"]} for r in ss.established_rows(L)]
    allr = ug._all_rows(L, ev, proj, frac)
    scaled = L.cfg["scaled"]
    for r in allr:
        ln = L.o_lines["bat" if r["role"] == "H" else "pit"].get(r["pid"], {}).get(L.cfg["out_year"])
        if not ln:
            r["use"] = 0.0
        elif r["role"] == "H":
            r["use"] = ln["pa"] / frac if scaled and frac > 0 else ln["pa"]
        else:
            r["use"] = ln["ip"] / frac if scaled and frac > 0 else ln["ip"]
    for r in est:
        r["use"] = usage_of(L, r["pid"], r["role"], frac)
    return est, allr


def stats(rows: list[dict[str, Any]], shift: float) -> tuple[float, float, float, float]:
    y = [r["actual"] for r in rows]
    ya = [r["actual"] - shift * r["use"] for r in rows]
    p = [r["p"] for r in rows]
    return (ss.r2(p, y), ss.mean([a - b for a, b in zip(y, p)]) or 0.0, ss.r2(p, ya), ss.mean([a - b for a, b in zip(ya, p)]) or 0.0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--leagues", nargs="+", default=["vmlb", "emlb", "ppl"])
    a = ap.parse_args()
    ref = a.runs[0]
    w = [f"# Raw and shift-adjusted scorecard: {' | '.join(a.runs)} (reference {ref})\n",
         "Shift = the change in the league's realized WAR per PA (hitters) or per IP (starters, relievers) from the as-of season to the scored "
         "season, by role (`scorecard_shift_gate.py`). Adjusted actual = actual - shift x the player's own playing time.\n"]
    shifts: list[str] = []
    tables: dict[str, list[str]] = {"1": [], "1b": []}
    verdict: list[str] = []
    head = ("| league | role | n | run | R² raw | bias raw | R² adjusted | bias adjusted | adj. R² vs ref | adj. bias toward 0 | gate |\n"
            "|---|---|---|---|---|---|---|---|---|---|---|")
    for lg in a.leagues:
        ss.NEW = ref
        L = ss.League(lg)
        frac = ug._season_fraction(L)
        out_year, prior = L.cfg["out_year"], L.cfg["out_year"] - 1
        sh: dict[str, float] = {}
        for role in ("H", "SP", "RP"):
            l1, n1 = level(L, prior, role, frac)
            l2, n2 = level(L, out_year, role, frac)
            sh[role] = l2 - l1
            unit = "PA" if role == "H" else "IP"
            per = 600 if role == "H" else 100
            shifts.append(f"| {lg} | {role} | {prior}: {l1 * per:.3f} (n {n1}) | {out_year}: {l2 * per:.3f} (n {n2}) | {(l2 - l1) * per:+.3f} WAR per {per} {unit} |")
        data = {tag: rows_for(L, tag, lg, frac) for tag in a.runs}
        for si, sec in ((0, "1"), (1, "1b")):
            for role in ("H", "SP", "RP"):
                base = [r for r in data[ref][si] if r["role"] == role]
                if len(base) < 15:
                    continue
                rb = stats(base, sh[role])
                for tag in a.runs:
                    rows = [r for r in data[tag][si] if r["role"] == role]
                    s = stats(rows, sh[role])
                    if tag == ref:
                        gate = "reference"
                        d = tw = ""
                    else:
                        tw_ok = abs(s[3]) <= abs(rb[3]) + 1e-9
                        r2_ok = s[2] >= rb[2] - 0.01
                        d, tw = f"{s[2] - rb[2]:+.3f}", "yes" if tw_ok else "NO"
                        gate = "pass" if tw_ok and r2_ok else "FAIL"
                        if role == "H":
                            verdict.append(f"| {sec} | {lg} | {tag} | {gate} | adj. bias {rb[3]:+.2f} -> {s[3]:+.2f}, adj. R² {rb[2]:.3f} -> {s[2]:.3f} (raw bias {rb[1]:+.2f} -> {s[1]:+.2f}, raw R² {rb[0]:.3f} -> {s[0]:.3f}) |")
                    tables[sec].append(f"| {lg} | {role} | {len(rows)} | {tag} | {s[0]:.3f} | {s[1]:+.2f} | {s[2]:.3f} | {s[3]:+.2f} | {d} | {tw} | {gate} |")
    w += ["## League shift by role (realized WAR level, as-of season -> scored season)\n", "| league | role | as-of season | scored season | shift |", "|---|---|---|---|---|", *shifts]
    w += ["\n## Hitter gate, summary (adjusted numbers decide)\n", "| section | league | run | verdict | numbers |", "|---|---|---|---|---|", *verdict]
    w += ["\n## Section 1: established players\n", head, *tables["1"], "\n## Section 1b: every MLB-level player with a projection, zero seasons included\n", head, *tables["1b"]]
    Path(a.out).write_text("\n".join(w) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
