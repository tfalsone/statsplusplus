#!/usr/bin/env python3
"""Pitcher spine aging re-measured within player: tools, spine WAR and realized WAR by age (report only; finalization
STATUS 3uu Step 3).

Reads a golden copy (``--gold``, ``mode=ro``) through ``aging_curves.Lg`` (ratings history in 20-80, the league's clean
one-year cycles, the pitcher spine ``pitcher_run_space``) and ``evaluation_store``. vMLB and PPL; eMLB has no clean cycle.

Population: pitchers established at the cycle start (>= 30 MLB IP in the start year or the one before, as ``aging_curves``),
aged 24-34 at the start snapshot. Role = SP when GS / G >= .5 in the season before the cycle start, else RP.
Per player and cycle, per year: the change of stuff / movement (the league's movement tool) / control / stamina (20-80
points); the spine's WAR per 9 IP in the role (``pitcher_runs.war9``, PBABIP at the start value) and the spine season WAR
(``pitcher_runs.peak_war``, stamina at the start value). A player with no rating row at the cycle end is stalled (change 0).
Realized (survivors only: >= 30 IP in both seasons): the change of blended WAR per 9 IP between the season completed before
the cycle start and the one completed before its end (a snapshot from October on closes that year's season). Gap = realized
WAR/9 change - spine WAR/9 change on the same survivors. WAR/9 quantities are shown per role season (x 180 / 9 for SP,
x 65 / 9 for RP). Spine residual = realized - spine WAR/9 in the season before (start ratings) and after (end ratings).

Bands 24-26 / 27-29 / 30-32 / 33-34; 90% bootstrap CIs (players). Beside them: the §3pp additive curve (``--curves``
``<league>.json``, the per-tool yearly changes the prototype applied, D1-blended; golden copies) and its leave-one-out
twin (``<curves>_loo/<league>.json``, what the as-of copies applied) put through the spine at each band's mean start tools.

    python3 scripts/research/pitcher_aging_spine.py --gold golden-agH --curves data/baselines/aging3nn/curves --out F
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import sys
import zlib
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import aging_curves as ac  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as prn  # noqa: E402

BANDS = (("24-26", 24, 26), ("27-29", 27, 29), ("30-32", 30, 32), ("33-34", 33, 34), ("all", 24, 34))
KEYS = ("stuff", "movement", "control", "stamina", "war9", "season_war")
ROLE_IP = {"SP": 180.0, "RP": 65.0}     # WAR/9 shown per role season (scorecard_score.FULL_IP)
MIN_READ = 15


def _season_closed(d: str) -> int:
    x = date.fromisoformat(d)
    return x.year if x.month >= 10 else x.year - 1


def collect(lg: ac.Lg) -> list[dict[str, Any]]:
    gs: dict[tuple[int, int], tuple[float, float, float, float]] = {}
    for p, y, g, s, outs, w in lg.conn.execute(
            "SELECT player_id, year, SUM(g), SUM(gs), SUM(outs), SUM((war + COALESCE(ra9war, war)) / 2.0) "
            "FROM mlb_pitching_stats WHERE split_id=1 GROUP BY 1, 2"):
        gs[(int(p), int(y))] = (float(g or 0), float(s or 0), float(outs or 0) / 3.0, float(w or 0))
    out: list[dict[str, Any]] = []
    if lg.space is None:
        return out
    mk = lg.mov_key
    for d0, d1 in lg.cycles:
        yrs = (date.fromisoformat(d1) - date.fromisoformat(d0)).days / 365.25
        y0 = int(d0[:4])
        sb, sa = _season_closed(d0), _season_closed(d1)
        a0, a1 = lg.hist[d0], lg.hist[d1]
        for p, x in a0.items():
            if p not in lg.is_p or not lg.established(p, y0, True):
                continue
            age = ac._age(lg.dob.get(p), d0)
            if age is None or not 24 <= age <= 34 or any(x[k] is None for k in ("stf", mk, "ctrl")):
                continue
            g, s, _, _ = gs.get((p, sb), (0.0, 0.0, 0.0, 0.0))
            sp = g > 0 and s / g >= 0.5
            stm = x["stm"]
            t0 = {"stuff": x["stf"], "movement": x[mk], "control": x["ctrl"], "pbabip": x["pbabip"]}
            y = a1.get(p)
            stalled = y is None or any(y[k] is None for k in ("stf", mk, "ctrl"))
            t1 = t0 if stalled or y is None else {"stuff": y["stf"], "movement": y[mk], "control": y["ctrl"],
                                                  "pbabip": x["pbabip"]}
            u = (ROLE_IP["SP"] if sp else ROLE_IP["RP"]) / 9.0     # WAR/9 -> WAR per role season
            s0, s1 = prn.war9(lg.space, t0, sp), prn.war9(lg.space, t1, sp)
            ch = {k: (float(t1[k] or 0) - float(t0[k] or 0)) / yrs for k in ("stuff", "movement", "control")}
            ch["stamina"] = 0.0 if stalled or stm is None or y is None or y["stm"] is None else (y["stm"] - stm) / yrs
            ch["war9"] = u * (s1 - s0) / yrs
            ch["season_war"] = (prn.peak_war(lg.space, t1, sp, stm) - prn.peak_war(lg.space, t0, sp, stm)) / yrs
            r: dict[str, Any] = {"pid": p, "age": age, "role": "SP" if sp else "RP", "stalled": stalled, "t0": t0,
                                 "stm": stm, **ch, "real9": None}
            b, a = gs.get((p, sb)), gs.get((p, sa))
            if b and a and b[2] >= 30 and a[2] >= 30:
                rb, ra = 9 * b[3] / b[2], 9 * a[3] / a[2]
                r["real9"] = u * (ra - rb) / yrs
                r["res0"], r["res1"] = u * (rb - s0), u * (ra - s1)
            out.append(r)
    return out


def ci(v: list[float], seed: str) -> str:
    if len(v) < 5:
        return f"n {len(v)}"
    m, lo, hi = ac._ci(v, zlib.crc32(seed.encode()))
    return f"{m:+.2f} [{lo:+.2f}, {hi:+.2f}]"


def curve_war(lg: ac.Lg, curves: dict[str, Any], rows: list[dict[str, Any]], role: str, a_lo: int, a_hi: int) -> str:
    """Spine WAR/9 change a year implied by the applied additive per-tool curve at the band's mean start tools."""
    rr = [r for r in rows if r["role"] == role and a_lo <= r["age"] <= a_hi]
    d = (curves.get("pitcher_d") or curves.get("d") or {})
    if not rr or lg.space is None:
        return "-"
    t0 = {k: st.mean(float(r["t0"][k]) for r in rr) for k in ("stuff", "movement", "control")}
    pb = [float(r["t0"]["pbabip"]) for r in rr if r["t0"]["pbabip"] is not None]
    t0["pbabip"] = st.mean(pb) if pb else None  # type: ignore[assignment]
    vals = []
    for a in range(a_lo, a_hi + 1):
        dt = {k: float(d.get(f"P_{k}", {}).get(str(a), 0.0)) for k in ("stuff", "movement", "control")}
        t1 = {**t0, **{k: t0[k] + dt[k] for k in dt}}
        vals.append(ROLE_IP[role] / 9.0 * (prn.war9(lg.space, t1, role == "SP") - prn.war9(lg.space, t0, role == "SP")))
    return f"{st.mean(vals):+.2f}"


def report(gold: str, curves_dir: Path) -> list[str]:
    out = ["# Pitcher spine aging, within player (report only)", "",
           "Definitions in the header of `pitcher_aging_spine.py`. Tools in 20-80 points a year; spine and realized WAR/9 changes shown per role season (x 180 / 9 SP, x 65 / 9 RP) and spine season WAR, a "
           "year; [90% CI]; stalled = no rating row at the cycle end (change 0); realized and gap: survivors with >= 30 IP "
           "in both seasons. n < 15 reported, not read.", ""]
    for lg_name, label in (("vmlb", "vMLB"), ("ppl", "PPL")):
        lg = ac.Lg(gold, lg_name)
        rows = collect(lg)
        cpath = curves_dir / f"{lg_name}.json"
        curves = json.loads(cpath.read_text()) if cpath.exists() else {}
        lpath = curves_dir.parent / f"{curves_dir.name}_loo" / f"{lg_name}.json"
        loo = json.loads(lpath.read_text()) if lpath.exists() else {}
        out += [f"## {label} (cycles: {', '.join(f'{a} -> {b}' for a, b in lg.cycles)}; movement tool `{lg.mov_key}`)", ""]
        for role in ("SP", "RP"):
            out += [f"### {role}", "", "| band | n (stalled) | stuff | movement | control | stamina | spine WAR/9 (per role season) | spine season WAR | "
                    "additive curve (per role season): golden / as-of (leave-one-out) | survivors n | realized | spine (survivors) | gap |",
                    "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for lab, lo, hi in BANDS:
                rr = [r for r in rows if r["role"] == role and lo <= r["age"] <= hi]
                sv = [r for r in rr if r["real9"] is not None]
                n = len(rr)
                nr = "" if n >= MIN_READ else ", not read"
                cells = [ci([float(r[k]) for r in rr], f"{lg_name}{role}{lab}{k}") for k in KEYS]
                cw = (f"{curve_war(lg, curves, rows, role, lo, hi)} / {curve_war(lg, loo, rows, role, lo, hi)}"
                      if lab != "all" else "-")
                out.append(f"| {lab} | {n} ({sum(r['stalled'] for r in rr)}{nr}) | " + " | ".join(cells) + f" | {cw} | "
                           f"{len(sv)} | {ci([r['real9'] for r in sv], lg_name + role + lab + 'r')} | "
                           f"{ci([r['war9'] for r in sv], lg_name + role + lab + 's')} | "
                           f"{ci([r['real9'] - r['war9'] for r in sv], lg_name + role + lab + 'g')} |")
            out.append("")
        out += ["Spine residual (survivors, WAR per role season): realized - spine in the season before (start ratings) and "
                "in the season after (end ratings); a residual that falls with age is decline the ratings do not carry.", "",
                "| role | band | n | residual before | residual after | after - before |", "|---|---|---|---|---|---|"]
        for role in ("SP", "RP"):
            for lab, lo, hi in BANDS:
                sv = [r for r in rows if r["role"] == role and lo <= r["age"] <= hi and r["real9"] is not None]
                out.append(f"| {role} | {lab} | {len(sv)}{'' if len(sv) >= MIN_READ else ' (not read)'} | "
                           f"{ci([r['res0'] for r in sv], lg_name + role + lab + 'r0')} | "
                           f"{ci([r['res1'] for r in sv], lg_name + role + lab + 'r1')} | "
                           f"{ci([r['res1'] - r['res0'] for r in sv], lg_name + role + lab + 'rd')} |")
        out.append("")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--gold", default="golden-agH")
    ap.add_argument("--curves", type=Path, default=ac.BASE / "aging3nn" / "curves")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.write_text("\n".join(report(a.gold, a.curves)) + "\n")
    print(a.out, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
