#!/usr/bin/env python3
"""Ratings aging against WAR aging (report only; finalization STATUS 3mm Step 4).

Reads one evaluated golden copy (``--gold``, ``mode=ro``): MLB batting and pitching seasons (``mlb_*_stats``, split 1,
summed per player and year), the ratings snapshots through ``development_rates._History`` with the D3 exclusions, the
run-space calibration, and the stored evaluations and value paths through ``evaluation_store``.

realized  Within-player aging of realized MLB WAR. Season age = age on July 1. Complete seasons only (league PA total
          >= 90% of the median season). Hitters: WAR per 600 PA, a season counting at >= 200 PA. Pitchers: blended WAR
          ((war + ra9war) / 2, war alone when ra9war is NULL) per role innings (SP 180, RP 65; role = GS >= half of G), a
          season counting at >= 50 IP (SP) / 20 IP (RP). Base = the player's own PA- (IP-) weighted rate over his age-25 and
          age-26 seasons, needing >= 400 PA (>= 100 IP SP / 40 IP RP) in total; pitchers keep their base role. Curve R(a) =
          sum of rates at age a / sum of the same players' base rates (a ratio of means, ages 24-33). Survivorship, two
          ways: (S) survivors only (a player counts at an age only with a counting season); (R) drop-outs at replacement (a
          based player whose age-a season is a complete season of the league counts at 0 when he has no counting season at
          that age, so leaving MLB is a loss, a lower bound). The truth lies between (S) and (R).
tables    The model's aging, rebased to 25-26 = 1: ``AGING_HITTER`` / ``AGING_PITCHER`` (constants) and the hitter facet
          curves the value path uses (``facet_runs.AGING_BAT`` / ``AGING_BASERUNNING`` / ``AGING_DEFENSE``; established
          hitters age by their run-weighted blend, ``facet_aging_mult``), and the league-average established hitter's blend.
chain     What the rating decline implies: established hitters (>= 400 MLB PA in the season of each snapshot) over the
          league's clean one-year cycles (D3, quiet-period cycles one season apart), mean yearly change of the bat unit
          (tool -> wOBA fit) by age at the cycle start, turned into WAR per 600 PA (x 600 / woba_scale / runs_per_win) and
          cumulated from 25.5 onto the hitters' mean base rate. Bat only (fielding and baserunning ratings also decline,
          STATUS 3mm Step 2; not in this line).
value     Estimated, not built: established players' stored value paths (stat confidence >= 0.5) if aging followed the
          measured curve instead of the model's. Each path year's WAR becomes war(a0) x R(a) / R(a0) in place of war(a0) x
          M(a) / M(a0) (a0 = the path's first age; M = the player's own model multiplier; R beyond 24-33 extended with the
          model's shape), valued at that year's stored value per WAR (time-discounted). Reported for R(S) and R(R) smoothed
          over three ages.

    python3 scripts/research/aging_study.py --gold golden-pos-H2 --out-dir D
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev_coverage as dc  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.prospect_valuation import facet_runs_from_grades  # noqa: E402
from statsplusplus.evaluation.constants import AGING_HITTER, AGING_PITCHER  # noqa: E402
from statsplusplus.evaluation.facet_runs import (AGING_BASERUNNING, AGING_BAT, AGING_DEFENSE,  # noqa: E402
                                                 _aging_mult, facet_aging_mult)
from statsplusplus.evaluation.war import aging_mult  # noqa: E402
from statsplusplus.models.development import MeasureSpec  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
AGES = range(24, 34)
ROLE_IP = {"SP": 180.0, "RP": 65.0}


def _ro(p: Path) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _season_age(dob: Optional[str], year: int) -> Optional[int]:
    if not dob:
        return None
    b = date.fromisoformat(str(dob)[:10])
    return year - b.year - ((7, 1) < (b.month, b.day))


class League:
    def __init__(self, gold: str, lg: str) -> None:
        self.lg = lg
        self.dir = BASE / gold / lg
        self.L = dc.League(gold, lg)
        self.ctx = self.L.ctx
        self.conn = _ro(self.dir / "league.db")
        self.dob = {int(r[0]): r[1] for r in self.conn.execute("SELECT player_id, date_of_birth FROM players")}
        pa_year = {int(r[0]): float(r[1] or 0) for r in self.conn.execute(
            "SELECT year, SUM(pa) FROM mlb_batting_stats WHERE split_id=1 GROUP BY 1")}
        med = st.median(pa_year.values()) if pa_year else 0
        self.complete = {y for y, v in pa_year.items() if v >= 0.9 * med}
        self.bat: dict[int, dict[int, tuple[float, float]]] = defaultdict(dict)        # pid -> year -> (war, pa)
        for r in self.conn.execute("SELECT player_id, year, SUM(war), SUM(pa) FROM mlb_batting_stats WHERE split_id=1 "
                                   "GROUP BY 1, 2"):
            if int(r[1]) in self.complete:
                self.bat[int(r[0])][int(r[1])] = (float(r[2] or 0), float(r[3] or 0))
        self.pit: dict[int, dict[int, tuple[float, float, str]]] = defaultdict(dict)   # pid -> year -> (war, ip, role)
        for r in self.conn.execute(
                "SELECT player_id, year, SUM(war), SUM(COALESCE(ra9war, war)), SUM(ip), SUM(g), SUM(gs) FROM mlb_pitching_stats "
                "WHERE split_id=1 GROUP BY 1, 2"):
            if int(r[1]) in self.complete:
                g, gs = float(r[5] or 0), float(r[6] or 0)
                self.pit[int(r[0])][int(r[1])] = ((float(r[2] or 0) + float(r[3] or 0)) / 2, float(r[4] or 0),
                                                  "SP" if g and gs >= 0.5 * g else "RP")
        self.recs = {int(r["player_id"]): r for r in store.evaluation_records(self.conn)}
        self.rs = dict(self.ctx.run_space or {})
        self.max_year = max(self.complete) if self.complete else 0

    # -- realized --------------------------------------------------------
    def hitter_seasons(self) -> dict[int, dict[int, tuple[float, float]]]:
        """pid -> age -> (WAR per 600, PA) for counting seasons; pitchers' batting is left out."""
        out: dict[int, dict[int, tuple[float, float]]] = defaultdict(dict)
        for p, ys in self.bat.items():
            if p in self.pit and sum(v[1] for v in self.pit[p].values()) > 50:
                continue
            for y, (w, pa) in ys.items():
                a = _season_age(self.dob.get(p), y)
                if a is not None and pa >= 200:
                    out[p][a] = (600.0 * w / pa, pa)
        return out

    def curve(self, kind: str) -> dict[str, Any]:
        """R(a) for hitters ('H') or pitchers ('SP' / 'RP' by base role), both survivorship treatments."""
        if kind == "H":
            seas = self.hitter_seasons()
            need = 400.0
        else:
            seas = defaultdict(dict)
            for p, ys in self.pit.items():
                for y, (w, ip, role) in ys.items():
                    a = _season_age(self.dob.get(p), y)
                    if a is None or ip < (50 if role == "SP" else 20):
                        continue
                    seas[p][a] = (ROLE_IP[role] * w / ip, ip, role)  # type: ignore[assignment]
            need = 100.0 if kind == "SP" else 40.0
        base: dict[int, float] = {}
        for p, ages in seas.items():
            b = [ages[a] for a in (25, 26) if a in ages]
            if kind != "H":
                b = [x for x in b if x[2] == kind]  # type: ignore[misc]
            if not b or sum(x[1] for x in b) < need:
                continue
            base[p] = sum(x[0] * x[1] for x in b) / sum(x[1] for x in b)
        out: dict[str, Any] = {"n_base": len(base), "mean_base": st.mean(base.values()) if base else float("nan")}
        # delta method: same player, adjacent ages, harmonic-mean playing-time weights; chained from 25.5
        dl: dict[int, tuple[float, int]] = {}
        for a in range(23, 33):
            num = den = 0.0
            n = 0
            for p, ages in seas.items():
                if a in ages and a + 1 in ages:
                    x, y = ages[a], ages[a + 1]
                    if kind != "H" and not (x[2] == kind and y[2] == kind):  # type: ignore[misc]
                        continue
                    w = 2 * x[1] * y[1] / (x[1] + y[1])
                    num += w * (y[0] - x[0])
                    den += w
                    n += 1
            dl[a] = (num / den if den else 0.0, n)
        mb = out["mean_base"]
        dr_: dict[int, tuple[float, int]] = {}
        for a in AGES:
            if a >= 26:
                cum = 0.5 * dl[25][0] + sum(dl[k][0] for k in range(26, a))
            elif a == 25:
                cum = -0.5 * dl[25][0]
            else:
                cum = -0.5 * dl[25][0] - dl[24][0]
            dr_[a] = ((mb + cum) / mb if mb == mb and mb else float("nan"), dl.get(a, (0.0, 0))[1])
        out["D"] = dr_
        for mode in ("S", "R"):
            r: dict[int, tuple[float, int]] = {}
            for a in AGES:
                num = den = 0.0
                n = 0
                for p, b in base.items():
                    dob = self.dob.get(p)
                    if not dob:
                        continue
                    bd = date.fromisoformat(str(dob)[:10])
                    year = bd.year + a + (1 if (7, 1) < (bd.month, bd.day) else 0)
                    if a in seas[p]:
                        num += seas[p][a][0]
                    elif mode == "R" and a > 26 and year in self.complete:
                        num += 0.0
                    else:
                        continue
                    den += b
                    n += 1
                r[a] = (num / den if den > 0 else float("nan"), n)
            out[mode] = r
        return out

    # -- chain -----------------------------------------------------------
    def chain(self) -> dict[int, tuple[float, int]]:
        """Mean yearly bat-unit change in WAR / 600 by age at the cycle start, established hitters."""
        fit = self.L.fit
        if not fit:
            return {}
        c = dr.collect(self.L.conn, dr.HITTER, scale=self.L.scale, woba_fit=fit, spec=MeasureSpec(), switch_pairs=self.L.pairs)
        h = c.hist
        if h is None:
            return {}
        keep = [cy for cy in c.cycles if dc._month_ok(*cy)]
        ws, rpw = float(self.rs.get("woba_scale", 1.28)), float((self.rs.get("anchor") or {}).get("runs_per_win", 9.5))
        by: dict[int, list[float]] = defaultdict(list)
        for d0, d1 in keep:
            y0, y1 = int(d0[:4]), int(d1[:4])
            yrs = (date.fromisoformat(d1) - date.fromisoformat(d0)).days / 365.25
            for p, x in h.snaps[d0].items():
                if p not in h.snaps[d1]:
                    continue
                if self.bat.get(p, {}).get(y0, (0, 0))[1] < 400 or self.bat.get(p, {}).get(y1, (0, 0))[1] < 400:
                    continue
                a = _season_age(self.dob.get(p), y0)
                if a is None:
                    continue
                by[a].append((h.snaps[d1][p].c - x.c) / yrs * 600.0 / ws / rpw)
        return {a: (st.mean(v), len(v)) for a, v in by.items() if len(v) >= 8}


def _rebased(table: dict[int, float], a: int) -> float:
    base = (_aging_mult(25, table) + _aging_mult(26, table)) / 2
    return _aging_mult(a, table) / base if base else float("nan")


def _smooth(r: dict[int, tuple[float, int]]) -> dict[int, float]:
    out: dict[int, float] = {}
    for a in AGES:
        xs = [(r[b][0], r[b][1]) for b in (a - 1, a, a + 1) if b in r and r[b][0] == r[b][0] and r[b][1] > 0]
        n = sum(w for _, w in xs)
        out[a] = sum(v * w for v, w in xs) / n if n else float("nan")
    return out


def _ext(r: dict[int, float], m: Any, a: float) -> float:
    """R at age a: measured over 24-33, extended outside with the model's shape m(a)."""
    ai = int(round(a))
    if ai < 24:
        return r[24] * m(ai) / m(24)
    if ai > 33:
        return r[33] * m(ai) / m(33)
    return r[ai]


def section(gold: str) -> list[str]:
    out = ["# Step 4: ratings aging against WAR aging (report only)", "",
           "Definitions in the header of `aging_study.py`. R(a) = realized rate at age a / the same players' own 25-26 rate. "
           "(S) survivors only; (R) drop-outs after 26 counted at replacement (0) in the league's complete seasons. Delta: the "
           "same player's change between adjacent ages (both counting seasons, harmonic-mean PA / IP weights), chained from "
           "25.5 onto the mean base; survivors only, and free of the base-season selection.", ""]
    est: dict[str, list[str]] = {}
    for lg, label in LEAGUES:
        L = League(gold, lg)
        curves = {k: L.curve(k) for k in ("H", "SP", "RP")}
        ch = L.chain()
        # average established hitter's facet blend
        blends = []
        for p, r in L.recs.items():
            if r["bucket"] in ("SP", "RP") or (r["stat_confidence"] or 0) < 0.5:
                continue
            g = L.conn.execute("SELECT offensive_grade, baserunning_value, defensive_value FROM latest_ratings WHERE player_id=?",
                               (p,)).fetchone()
            fr_ = facet_runs_from_grades(g[0], g[1], g[2]) if g else None
            if fr_:
                blends.append(fr_)
        def blend_m(a: float) -> float:
            if not blends:
                return float("nan")
            return st.mean(facet_aging_mult(a, f.get("bat_runs", 0.0), f.get("baserunning_runs", 0.0),
                                            f.get("fielding_runs", 0.0)) for f in blends)
        bb = (blend_m(25) + blend_m(26)) / 2
        hb = curves["H"]["mean_base"]
        out += [f"## {label} (complete seasons {min(L.complete)}-{max(L.complete)})", "",
                f"Hitters with a 25-26 base: {curves['H']['n_base']} (mean base {hb:.2f} WAR / 600); SP {curves['SP']['n_base']} "
                f"(mean {curves['SP']['mean_base']:.2f} / 180 IP); RP {curves['RP']['n_base']} (mean {curves['RP']['mean_base']:.2f} / 65 IP).", "",
                "| age | hitters R(S) (n) | hitters R(R) (n) | hitters delta method (pairs) | AGING_HITTER | AGING_BAT | "
                "AGING_DEFENSE | AGING_BASERUNNING | established-hitter blend | chain (bat ratings) | SP R(S) / R(R) / delta | "
                "RP R(S) / R(R) / delta | AGING_PITCHER |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        def d(k: int) -> float:          # yearly change from age k to k + 1 (0 where unmeasured)
            return ch.get(k, (0.0, 0))[0]
        chain_r: dict[int, float] = {}
        for a in AGES:
            if a >= 26:
                cum = 0.5 * d(25) + sum(d(k) for k in range(26, a))
            elif a == 25:
                cum = -0.5 * d(25)
            else:
                cum = -0.5 * d(25) - d(24)
            chain_r[a] = (hb + cum) / hb if hb else float("nan")

        def cell(c: dict[str, Any], mode: str, a: int) -> str:
            v, n = c[mode].get(a, (float("nan"), 0))
            return f"{v:.2f} ({n})" if v == v and n else "-"
        for a in AGES:
            out.append(f"| {a} | {cell(curves['H'], 'S', a)} | {cell(curves['H'], 'R', a)} | {cell(curves['H'], 'D', a)} | "
                       f"{_rebased(AGING_HITTER, a):.2f} | "
                       f"{_rebased(AGING_BAT, a):.2f} | {_rebased(AGING_DEFENSE, a):.2f} | {_rebased(AGING_BASERUNNING, a):.2f} | "
                       f"{blend_m(a) / bb:.2f} | {chain_r[a]:.2f} | {cell(curves['SP'], 'S', a).split(' ')[0]} / "
                       f"{cell(curves['SP'], 'R', a).split(' ')[0]} / {cell(curves['SP'], 'D', a).split(' ')[0]} | "
                       f"{cell(curves['RP'], 'S', a).split(' ')[0]} / {cell(curves['RP'], 'R', a).split(' ')[0]} / "
                       f"{cell(curves['RP'], 'D', a).split(' ')[0]} | {_rebased(AGING_PITCHER, a):.2f} |")
        out += ["", "Chain inputs (mean yearly bat-unit change of established hitters as WAR / 600, n): " +
                ", ".join(f"{a} {v:+.2f} ({n})" for a, (v, n) in sorted(ch.items())), ""]
        # value-path estimate
        rows = []
        for mode in ("S", "R", "D"):
            rh, rsp, rrp = _smooth(curves["H"][mode]), _smooth(curves["SP"][mode]), _smooth(curves["RP"][mode])
            tot = {"H": 0.0, "P": 0.0}
            dwar = {"H": 0.0, "P": 0.0}
            cnt = {"H": 0, "P": 0}
            byage: dict[str, float] = defaultdict(float)
            for p, r in L.recs.items():
                if (r["stat_confidence"] or 0) < 0.5 or r["fv"] is not None:
                    continue
                path = store.get_path(L.conn, p)
                if not path:
                    continue
                b = r["bucket"]
                if b in ("SP", "RP"):
                    def m(a: float, b: str = b) -> float:
                        return aging_mult(a, b, L.ctx.weights)
                    rr = rsp if b == "SP" else rrp
                    k = "P"
                else:
                    g = L.conn.execute("SELECT offensive_grade, baserunning_value, defensive_value FROM latest_ratings "
                                       "WHERE player_id=?", (p,)).fetchone()
                    f = facet_runs_from_grades(g[0], g[1], g[2]) if g else None

                    def m(a: float, f: Any = f) -> float:
                        return (facet_aging_mult(a, f.get("bat_runs", 0.0), f.get("baserunning_runs", 0.0),
                                                 f.get("fielding_runs", 0.0)) if f else _aging_mult(a, AGING_BAT))
                    rr = rh
                    k = "H"
                if any(v != v for v in rr.values()):
                    continue
                a0 = float(path[0].age)
                w0 = path[0].war
                m0, r0 = m(a0), _ext(rr, m, a0)
                if m0 <= 0 or r0 <= 0:
                    continue
                d = 0.0
                for y in path:
                    if y.war <= 0.05:
                        continue
                    new = w0 * _ext(rr, m, float(y.age)) / r0
                    old = w0 * m(float(y.age)) / m0
                    d += (new - old) * (y.value / y.war)
                    dwar[k] += new - old
                tot[k] += d
                cnt[k] += 1
                grp = "<= 27" if a0 <= 27 else ("28-30" if a0 <= 30 else "31+")
                byage[f"{k}{grp}"] += d
            rows.append(f"| {mode} | {cnt['H']} | {dwar['H']:+,.0f} ({dwar['H'] / max(1, cnt['H']):+.2f} each) | "
                        f"{tot['H'] / 1e6:+,.1f} ({tot['H'] / 1e6 / max(1, cnt['H']):+.2f} each) | "
                        + " / ".join(f"{byage[f'H{gname}'] / 1e6:+,.1f}" for gname in ("<= 27", "28-30", "31+")) +
                        f" | {cnt['P']} | {dwar['P']:+,.0f} ({dwar['P'] / max(1, cnt['P']):+.2f} each) | "
                        f"{tot['P'] / 1e6:+,.1f} ({tot['P'] / 1e6 / max(1, cnt['P']):+.2f} each) | "
                        + " / ".join(f"{byage[f'P{gname}'] / 1e6:+,.1f}" for gname in ("<= 27", "28-30", "31+")) + " |")
        out += ["Value-path change if aging followed R (estimated, not built; $M of time-discounted path value; salaries "
                "unchanged, so this is the surplus change before the yearly floor at 0):", "",
                "| R | hitters n | hitters path WAR | hitters value ($M) | by first-path age <= 27 / 28-30 / 31+ ($M) | "
                "pitchers n | pitchers path WAR | pitchers value ($M) | by age ($M) |",
                "|---|---|---|---|---|---|---|---|---|"] + rows + [""]
        est[lg] = rows
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--gold", default="golden-pos-H2")
    ap.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    (a.out_dir / "aging.md").write_text("\n".join(section(a.gold)) + "\n")
    print(a.out_dir / "aging.md", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
