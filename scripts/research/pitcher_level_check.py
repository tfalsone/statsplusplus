#!/usr/bin/env python3
"""Hitter : pitcher FV gap by level, and how the spine prices near-ready pitchers (research only; frozen data).

Before step 4 of ``.kiro/specs/pitcher-evaluation/``. The lookback's ratings table mixed amateur pitchers (vMLB College / HS,
PPL and eMLB Draft) into the prospect pool, and 69 of vMLB's 100 FV >= 50 hitters are AAA or MLB-level rookies, so the gap may
sit in how the spine prices near-ready current ratings. Report only: nothing is tuned.

    levels    FV >= 50 and FV >= 45 counts by level, hitters (stored, --hitters snapshot) and pitchers (step 3 prototype on the
              --rates snapshot's rates), SP and RP by game role label
    ratings   prospect potentials vs MLB pitchers' current ratings per tool: professional levels, amateurs, and per level
    near      near-ready (AAA and MLB-level rookies): floor WAR (current ratings, no development) next to the WAR per season of
              established full-time MLB players at the same role, share whose floor reaches 2 WAR, IP volume used
    parts     near-ready pitchers' FV >= 50 count with one spine part at a time set to its pooled value
    timing    the per-league rates reader and the path tables (the step 4 fv_calc budget)
    all

    python3 scripts/research/pitcher_level_check.py all [--baseline baseline-s112] [--rates pe4b-after] [--hitters pe3-after]

Pitcher FV = ladder grade of the mean peak WAR on the absolute ladder (FV-20 floor = the league's hitter ``sat_bot``), shrunk
bottom anchor, no penalties; role = game label (11 starter). Hitter FV = the stored grade (penalties applied); the hitter floor
WAR is the distribution's floor (tool grade through the run space). Levels are the evaluation's labels (``prospect_fv.level``,
``players.csv`` level); "MLB" = an MLB-level player still under the rookie limits.

Pooled values (``parts``): IP volume and stamina slope ``PITCHER_IP_PRIOR``; ``delta_sp`` ``PITCHER_DELTA_SP_PRIOR``; ``beta``
(WAR per 9 per run per 9, the rating-to-WAR slope) ``PITCHER_BETA_PRIOR``; saturation top ``PITCHER_SAT_POOLED``; the intercept
has no pooled constant, so the unweighted mean of the three leagues' intercepts stands in. "Other league's spine" prices the
league's pitchers on the other primary league's whole spine (vMLB <-> PPL; eMLB on vMLB), which separates the ratings from the
pricing: if the count stays low on the other spine, the ratings drive it.
"""
from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pitcher_common as pc  # noqa: E402
from pitcher_dist_report import BASE, LEAGUES, ctx_for, with_spine  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data.prospect_valuation import level_key, outcome_context  # noqa: E402
from statsplusplus.evaluation import constants as K  # noqa: E402
from statsplusplus.evaluation import pitcher_dist as pdist  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as pr  # noqa: E402
from statsplusplus.evaluation import service  # noqa: E402
from statsplusplus.evaluation.outcome_dist import outcome_distribution  # noqa: E402
from statsplusplus.evaluation.surplus import fv_from_peak_war  # noqa: E402

LEVELS = ("MLB", "AAA", "AA", "A", "A-Short", "Rookie", "International", "College", "HS", "Draft")
AMATEUR = ("College", "HS", "Draft")
NEAR = ("MLB", "AAA")
WAR2 = 2.0
OTHER = {"vmlb": "ppl", "ppl": "vmlb", "emlb": "vmlb"}
FT = {"SP": 100.0, "RP": 40.0}          # full-time innings (the saturation sample's thresholds)
FT_PA = 400


def _q(values: Sequence[float], f: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(f * (len(s) - 1) + 0.5))] if s else float("nan")


def _grade(war: float, floor: float) -> int:
    return int(5 * round(fv_from_peak_war(war, "COF", None, war_floor=floor) / 5))


def _pct(n: int, d: int) -> str:
    return f"{n} ({100.0 * n / d:.1f} %)" if d else "-"


def _p3(v: Sequence[float]) -> str:
    return f"{_q(v, .1):+.2f} / {_q(v, .5):+.2f} / {_q(v, .9):+.2f}" if v else "-"


class League:
    def __init__(self, lg: str, args: argparse.Namespace) -> None:
        self.lg = lg
        t0 = time.time()
        self.ctx, self.space = with_spine(ctx_for(args.baseline, args.rates, lg), args.baseline, lg)
        t1 = time.time()
        self.rates = service.pitcher_tool_rates(self.ctx)
        t2 = time.time()
        self.tables = pdist.path_tables(self.rates)
        t3 = time.time()
        self.t_spine, self.t_reader, self.t_tables = t1 - t0, t2 - t1, t3 - t2
        self.floor = float((self.ctx.run_space or {}).get("anchor", {}).get("sat_bot", -1.0))
        self.conn = pc.conn_for(lg, args.baseline)
        self.conn.row_factory = sqlite3.Row
        self.scale = pc.scale_for(lg, args.baseline)
        self.tool = self.space.movement_tool
        self.pitchers = self._pitchers()
        self.hitters = self._hitters(args)
        self._mlb()

    def n(self, v: Any) -> Optional[float]:
        return norm_continuous(v, self.scale) if v is not None else None

    def _pitchers(self) -> list[dict[str, Any]]:
        mv = "hra" if self.tool == "hra" else "mov"
        out = []
        for r in self.conn.execute(f"""SELECT f.player_id, f.level, p.age, p.role, r.stf, r.{mv} mv, r.ctrl, r.pbabip, r.stm,
                                              r.pot_stf, r.pot_{mv} pmv, r.pot_ctrl
                                       FROM prospect_fv f JOIN players p USING(player_id) JOIN ratings r USING(player_id)
                                       WHERE p.role IN (11, 12, 13) AND f.fv IS NOT NULL"""):
            cur = {"stuff": self.n(r["stf"]), "movement": self.n(r["mv"]), "control": self.n(r["ctrl"])}
            pot = {"stuff": self.n(r["pot_stf"]), "movement": self.n(r["pmv"]), "control": self.n(r["pot_ctrl"])}
            if any(v is None for v in (*cur.values(), *pot.values())):
                continue
            x = {"pid": r["player_id"], "level": r["level"], "age": int(r["age"]), "sp": r["role"] == 11, "stamina": self.n(r["stm"]),
                 "cur": cur, "pot": pot, "pbabip": self.n(r["pbabip"])}
            d = self.outcome(x, self.space)
            x["d"], x["fv"] = d, _grade(d.mean_war, self.floor)
            x["ip"] = pr.expected_ip(self.space, x["sp"], x["stamina"])
            out.append(x)
        return out

    def outcome(self, x: dict[str, Any], space: pr.PitcherRunSpace) -> Any:
        return pdist.pitcher_outcome(space, pdist.table_for(self.tables, x["age"]), sp=x["sp"], stamina=x["stamina"], cur=x["cur"],
                                     pot=x["pot"], pbabip=x["pbabip"], bottom="shrunk")

    def _hitters(self, args: argparse.Namespace) -> list[dict[str, Any]]:
        oc = outcome_context(load_evaluation_context(BASE / args.baseline / "frozen" / self.lg))
        assert oc is not None
        out = []
        with open(BASE / args.hitters / f"{self.lg}_players.csv") as f:
            for r in csv.DictReader(f):
                if r["hitter"] != "1" or r["prospect"] != "1" or not r["fv"] or not r["tool_only_score"] or not r["true_ceiling"]:
                    continue
                d = outcome_distribution(float(r["tool_only_score"]), float(r["true_ceiling"]), float(r["age"]), level_key(r["level"]),
                                         r["bucket"], float(r["stat_confidence"] or 0.0), oc.prior, oc.comp_mapping, oc.run_anchor,
                                         oc.closure)
                out.append({"level": r["level"], "fv": int(r["fv"]), "d": d, "bucket": r["bucket"]})
        return out

    def _mlb(self) -> None:
        """Full-time MLB seasons of the league's last two complete seasons (top level, split 1)."""
        c = self.conn
        pit = c.execute("SELECT player_id, year, SUM(outs) / 3.0 ip, SUM(g) g, SUM(gs) gs, SUM((war + COALESCE(ra9war, war)) / 2.0) war "
                        "FROM pitching_stats WHERE league_id IS NULL AND split_id = 1 GROUP BY player_id, year").fetchall()
        bat = c.execute("SELECT b.player_id, b.year, SUM(b.pa) pa, SUM(b.war) war FROM batting_stats b JOIN players p USING(player_id) "
                        "WHERE b.league_id IS NULL AND b.split_id = 1 AND p.pos != 1 AND p.role NOT IN (11, 12, 13) "
                        "GROUP BY b.player_id, b.year").fetchall()
        tot: dict[int, float] = {}
        for r in pit:
            tot[r["year"]] = tot.get(r["year"], 0.0) + (r["war"] or 0.0)
        for r in bat:
            tot[r["year"]] = tot.get(r["year"], 0.0) + (r["war"] or 0.0)
        full = [y for y in sorted(tot) if tot[y] >= 0.5 * max(tot.values())]
        self.seasons = tuple(full[-2:])
        self.mlb_pit: dict[str, list[dict[str, Any]]] = {"SP": [], "RP": []}
        for r in pit:
            if r["year"] not in self.seasons or not r["g"]:
                continue
            role = "SP" if (r["gs"] or 0) >= 0.5 * r["g"] else "RP"
            if (r["ip"] or 0) >= FT[role]:
                self.mlb_pit[role].append(dict(r))
        self.mlb_bat = [dict(r) for r in bat if r["year"] in self.seasons and (r["pa"] or 0) >= FT_PA]
        y = self.seasons[-1]
        mv = "hra" if self.tool == "hra" else "mov"
        ids = {r["player_id"] for r in pit if r["year"] == y and (r["ip"] or 0) >= 20}
        self.mlb_cur = [tuple(self.n(v) for v in r[1:]) for r in c.execute(f"SELECT player_id, stf, {mv}, ctrl FROM ratings")
                        if r[0] in ids and all(v is not None for v in r[1:])]


# ---------------------------------------------------------------------------
# a. levels
# ---------------------------------------------------------------------------

def t_levels(Ls: dict[str, League]) -> None:
    print("## a. FV >= 50 / FV >= 45 by level\n")
    print("Cells: FV >= 50 / FV >= 45 / prospects. Hitters: stored FV. Pitchers: step 3 prototype (label role).\n")
    for lg, L in Ls.items():
        levels = [lv for lv in LEVELS if any(x["level"] == lv for x in L.pitchers + L.hitters)]
        print(f"### {lg}\n")
        print("| group | " + " | ".join(levels) + " | all |")
        print("|---|" + "---|" * (len(levels) + 1))
        for name, pool in (("hitters", L.hitters), ("SP", [x for x in L.pitchers if x["sp"]]), ("RP", [x for x in L.pitchers if not x["sp"]])):
            cells = []
            for lv in (*levels, None):
                sel = [x for x in pool if lv is None or x["level"] == lv]
                cells.append(f"{sum(x['fv'] >= 50 for x in sel)} / {sum(x['fv'] >= 45 for x in sel)} / {len(sel)}" if sel else "-")
            print(f"| {name} | " + " | ".join(cells) + " |")
        print()


# ---------------------------------------------------------------------------
# b. ratings
# ---------------------------------------------------------------------------

def t_ratings(Ls: dict[str, League]) -> None:
    print("## b. Prospect potentials vs MLB pitchers' current ratings (20-80)\n")
    print("Cells: P50 / P90 / P99. MLB: pitchers with at least 20 MLB innings in the league's last complete season.\n")
    print("| league | group | n | stuff | movement tool | control |")
    print("|---|---|---|---|---|---|")
    f3 = lambda v: f"{_q(v, .5):.0f} / {_q(v, .9):.0f} / {_q(v, .99):.0f}" if v else "-"      # noqa: E731
    for lg, L in Ls.items():
        groups: list[tuple[str, list[tuple[float, float, float]]]] = []
        pot = lambda sel: [(x["pot"]["stuff"], x["pot"]["movement"], x["pot"]["control"]) for x in sel]       # noqa: E731
        groups.append(("prospects, professional levels", pot([x for x in L.pitchers if x["level"] not in AMATEUR])))
        groups.append(("prospects, amateurs", pot([x for x in L.pitchers if x["level"] in AMATEUR])))
        for lv in LEVELS:
            sel = [x for x in L.pitchers if x["level"] == lv]
            if sel:
                groups.append((f"  {lv}", pot(sel)))
        groups.append(("MLB pitchers, current", list(L.mlb_cur)))       # type: ignore[arg-type]
        for name, v in groups:
            if not v:
                continue
            print(f"| {lg} | {name} | {len(v)} | " + " | ".join(f3([r[i] for r in v]) for i in range(3)) + " |")
    print()


# ---------------------------------------------------------------------------
# c. near-ready
# ---------------------------------------------------------------------------

def t_near(Ls: dict[str, League]) -> None:
    print("## c. Near-ready (AAA and MLB-level rookies): floor WAR vs established MLB\n")
    print("Floor = current ratings, no development (pitchers: the spine with both tails bent, shrunk bottom; hitters: the tool grade")
    print("through the run space). Established = full-time MLB seasons (SP >= 100 IP, RP >= 40 IP by usage; hitters >= 400 PA) in the")
    print("league's last two complete seasons. Cells P10 / P50 / P90.\n")
    print("| league | group | near-ready n | floor WAR | floor >= 2 WAR | mean WAR (peak) | FV >= 50 | IP used (mean) | established n | established WAR | established >= 2 WAR | established IP (mean) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        hs = [h for h in L.hitters if h["level"] in NEAR]
        fl = [h["d"].floor_war for h in hs]
        ew = [r["war"] or 0.0 for r in L.mlb_bat]
        print(f"| {lg} | hitters | {len(hs)} | {_p3(fl)} | {_pct(sum(v >= WAR2 for v in fl), len(hs))} | "
              f"{sum(h['d'].mean_war for h in hs) / max(1, len(hs)):+.2f} | {sum(h['fv'] >= 50 for h in hs)} | - | {len(ew)} | {_p3(ew)} | "
              f"{_pct(sum(v >= WAR2 for v in ew), len(ew))} | - |")
        for role, sp in (("SP", True), ("RP", False)):
            ps = [x for x in L.pitchers if x["level"] in NEAR and x["sp"] == sp]
            fl = [x["d"].floor_war for x in ps]
            est = L.mlb_pit[role]
            ew = [r["war"] or 0.0 for r in est]
            print(f"| {lg} | {role} (label) | {len(ps)} | {_p3(fl)} | {_pct(sum(v >= WAR2 for v in fl), len(ps))} | "
                  f"{sum(x['d'].mean_war for x in ps) / max(1, len(ps)):+.2f} | {sum(x['fv'] >= 50 for x in ps)} | "
                  f"{sum(x['ip'] for x in ps) / max(1, len(ps)):.0f} | {len(ew)} | {_p3(ew)} | {_pct(sum(v >= WAR2 for v in ew), len(ew))} | "
                  f"{sum(r['ip'] for r in est) / max(1, len(est)):.0f} |")
    print()
    print("Near-ready pitchers' current ratings next to established MLB pitchers' (P50 / P90, 20-80; stuff / movement tool / control):\n")
    print("| league | group | n | stuff | movement tool | control | stamina |")
    print("|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        for role, sp in (("SP", True), ("RP", False)):
            ps = [x for x in L.pitchers if x["level"] in NEAR and x["sp"] == sp]
            if not ps:
                continue
            cells = [f"{_q([x['cur'][t] for x in ps], .5):.0f} / {_q([x['cur'][t] for x in ps], .9):.0f}" for t in pdist.TOOLS]
            st = [x["stamina"] for x in ps if x["stamina"] is not None]
            print(f"| {lg} | near-ready {role} | {len(ps)} | " + " | ".join(cells) + f" | {_q(st, .5):.0f} / {_q(st, .9):.0f} |")
        mc = L.mlb_cur
        print(f"| {lg} | MLB pitchers (all roles) | {len(mc)} | " +
              " | ".join(f"{_q([r[i] for r in mc], .5):.0f} / {_q([r[i] for r in mc], .9):.0f}" for i in range(3)) + " | - |")
    print()


# ---------------------------------------------------------------------------
# d. parts
# ---------------------------------------------------------------------------

def _variants(L: League, Ls: dict[str, League]) -> list[tuple[str, pr.PitcherRunSpace]]:
    s = L.space
    ip = {role: replace(r, mean_ip=K.PITCHER_IP_PRIOR[role]["mean_ip"], stamina_slope=K.PITCHER_IP_PRIOR[role]["slope"])
          for role, r in s.ip.items()}
    sat = {role: replace(a, sat_top=K.PITCHER_SAT_POOLED[role]["sat_top"]) for role, a in s.sat.items()}
    icpt = sum(x.space.intercept for x in Ls.values()) / len(Ls)
    allp = replace(s, ip=ip, sat=sat, delta_sp=K.PITCHER_DELTA_SP_PRIOR, beta=K.PITCHER_BETA_PRIOR, intercept=icpt)
    return [("league spine (prototype)", s), ("IP volume pooled", replace(s, ip=ip)),
            ("delta_sp pooled", replace(s, delta_sp=K.PITCHER_DELTA_SP_PRIOR)), ("intercept pooled (3-league mean)", replace(s, intercept=icpt)),
            ("beta pooled", replace(s, beta=K.PITCHER_BETA_PRIOR)), ("saturation top pooled", replace(s, sat=sat)),
            ("all five pooled", allp)]


def t_parts(Ls: dict[str, League]) -> None:
    print("## d. Near-ready pitchers' FV >= 50 with one spine part pooled at a time\n")
    print("Near-ready = AAA and MLB-level rookies; development and anchors otherwise as the prototype. Cells: FV >= 50 SP + RP")
    print("(mean peak WAR SP / RP). 'Other league's spine' = the whole spine of the other primary league with this league's rates.\n")
    print("| league | variant | value(s) | FV >= 50 (SP + RP) | mean peak WAR SP / RP |")
    print("|---|---|---|---|---|")
    for lg, L in Ls.items():
        ps = [x for x in L.pitchers if x["level"] in NEAR]
        sp = [x for x in ps if x["sp"]]
        rp = [x for x in ps if not x["sp"]]
        other = Ls[OTHER[lg]].space
        if other.movement_tool != L.space.movement_tool:
            other = None                                   # type: ignore[assignment]
        variants = _variants(L, Ls)
        if other is not None:
            o, s = other, L.space
            tag = OTHER[lg]
            variants += [(f"other league's spine ({tag})", o),
                         (f"{tag} IP volume", replace(s, ip=o.ip)),
                         (f"{tag} delta_sp", replace(s, delta_sp=o.delta_sp)),
                         (f"{tag} intercept", replace(s, intercept=o.intercept)),
                         (f"{tag} beta", replace(s, beta=o.beta)),
                         (f"{tag} saturation (all three anchors)", replace(s, sat=o.sat)),
                         (f"{tag} rating-to-runs map (rate fits, constants, centring)",
                          replace(s, rates=o.rates, hbp_rate=o.hbp_rate, bf_per_ip=o.bf_per_ip, bip_per_ip=o.bip_per_ip,
                                  babip_lg=o.babip_lg, rho=o.rho, xruns_mean=o.xruns_mean))]
        for name, space in variants:
            ds = {x["pid"]: L.outcome(x, space) for x in ps}
            n_sp = sum(_grade(ds[x["pid"]].mean_war, L.floor) >= 50 for x in sp)
            n_rp = sum(_grade(ds[x["pid"]].mean_war, L.floor) >= 50 for x in rp)
            m = lambda sel: sum(ds[x["pid"]].mean_war for x in sel) / max(1, len(sel))     # noqa: E731
            print(f"| {lg} | {name} | {_vals(name, L.space, space)} | {n_sp} + {n_rp} = {n_sp + n_rp} | {m(sp):+.2f} / {m(rp):+.2f} |")
    print()


def _vals(name: str, own: pr.PitcherRunSpace, s: pr.PitcherRunSpace) -> str:
    if name.startswith("IP"):
        return f"SP {own.ip['SP'].mean_ip:.0f} -> {s.ip['SP'].mean_ip:.0f}, RP {own.ip['RP'].mean_ip:.0f} -> {s.ip['RP'].mean_ip:.0f}"
    if name.startswith("delta"):
        return f"{own.delta_sp:.3f} -> {s.delta_sp:.3f}"
    if name.startswith("intercept"):
        return f"{own.intercept:+.3f} -> {s.intercept:+.3f}"
    if name.startswith("beta"):
        return f"{own.beta:.3f} -> {s.beta:.3f}"
    if name.startswith("saturation"):
        return f"SP {own.sat['SP'].sat_top:.2f} -> {s.sat['SP'].sat_top:.2f}, RP {own.sat['RP'].sat_top:.2f} -> {s.sat['RP'].sat_top:.2f}"
    if name.startswith("league"):
        return (f"IP {own.ip['SP'].mean_ip:.0f} / {own.ip['RP'].mean_ip:.0f}, delta {own.delta_sp:.3f}, c {own.intercept:+.3f}, "
                f"beta {own.beta:.3f}, top {own.sat['SP'].sat_top:.2f} / {own.sat['RP'].sat_top:.2f}")
    if " IP volume" in name:
        return f"SP {own.ip['SP'].mean_ip:.0f} -> {s.ip['SP'].mean_ip:.0f}, RP {own.ip['RP'].mean_ip:.0f} -> {s.ip['RP'].mean_ip:.0f}"
    if " delta_sp" in name:
        return f"{own.delta_sp:.3f} -> {s.delta_sp:.3f}"
    if " intercept" in name:
        return f"{own.intercept:+.3f} -> {s.intercept:+.3f}"
    if " beta" in name:
        return f"{own.beta:.3f} -> {s.beta:.3f}"
    if " saturation" in name:
        a, b = own.sat["SP"], s.sat["SP"]
        return f"SP mid {a.sat_mid:.2f} -> {b.sat_mid:.2f}, top {a.sat_top:.2f} -> {b.sat_top:.2f}"
    if "rating-to-runs" in name:
        ex = {"stuff": 40.0, "movement": 40.0, "control": 40.0, "pbabip": 50.0}
        return f"xruns9 of a 40/40/40 arm {pr.xruns9(own, ex):+.2f} -> {pr.xruns9(s, ex):+.2f} runs/9 (+ = worse than the league's average)"
    if name.startswith("other"):
        return (f"IP {s.ip['SP'].mean_ip:.0f} / {s.ip['RP'].mean_ip:.0f}, delta {s.delta_sp:.3f}, c {s.intercept:+.3f}, "
                f"beta {s.beta:.3f}, top {s.sat['SP'].sat_top:.2f} / {s.sat['RP'].sat_top:.2f}")
    return "-"


def t_timing(Ls: dict[str, League]) -> None:
    print("## Reader cost (this run, frozen data)\n")
    print("| league | pitcher_tool_rates (reader) | path tables | spine fit (calibrate's job, not fv_calc's) |")
    print("|---|---|---|---|")
    for lg, L in Ls.items():
        print(f"| {lg} | {L.t_reader:.1f}s | {L.t_tables:.2f}s | {L.t_spine:.1f}s |")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["levels", "ratings", "near", "parts", "timing", "all"])
    p.add_argument("--baseline", default="baseline-s112")
    p.add_argument("--rates", default="pe4b-after", help="eval_baseline snapshot holding <league>_development_rates.json")
    p.add_argument("--hitters", default="pe3-after", help="eval_baseline snapshot holding <league>_players.csv (hitter values)")
    args = p.parse_args()
    Ls = {lg: League(lg, args) for lg in LEAGUES}
    for name, fn in (("levels", t_levels), ("ratings", t_ratings), ("near", t_near), ("parts", t_parts), ("timing", t_timing)):
        if args.cmd in (name, "all"):
            fn(Ls)
    return 0


if __name__ == "__main__":
    sys.exit(main())
