#!/usr/bin/env python3
"""Established-player over-projection: what the next-season miss is made of (report only; finalization STATUS 3oo Step 1).

Inputs, all read only: the as-of engine runs of ``scorecard_build.py`` (``data/baselines/scorecard/<run>/root/data/<league>``;
``--head`` = HEAD, ``--armc`` = the current tables applied from the current age), scored by ``scorecard_score``'s
established-player rows against the following season (``data/baselines/baseline-s112/frozen``); ratings through each copy's
``latest_ratings`` (as-of) and the later copy's ``ratings_history``; stored evaluations and value paths through
``evaluation_store``. The as-of copies carry the later fielding and listed positions (STATUS §3a caveat); fielding is held at
that value in every ratings line below.

Projections compared (scored season = the path year whose season is the league's scored season: vMLB and eMLB path year 1,
PPL path year 0): (i) the stored path WAR at HEAD; (ii) tool_war, (iii) stat_war, (iv) the blend (stored peak_war), each put
on the path's basis (x path WAR / peak_war); (v) arm C's path WAR.

Decomposition of HEAD's miss, per player: actual - projected = usage + rate, with share = realized PA / 600 (hitters) or
realized IP / the spine's expected IP for the role and stamina (pitchers), projected rate = path war_rate (hitters; path WAR =
rate x u) or path WAR (pitchers): usage = projected rate x (share - u), rate = (actual / share - projected rate) x share. eMLB's
actual is already rescaled to a full season (share 1). Within rate: the ratings change over the season = the WAR the as-of
ratings imply against the ratings at the scored season's midpoint snapshot (the ``ratings_history`` snapshot nearest 1 July,
between 15 May and 15 September; hitters: bat runs from the tool -> wOBA fit plus baserunning from speed, / runs per win;
pitchers: spine WAR of stuff / movement / control), x share; and HEAD's built-in change = projected rate - peak_war (the aging
multiplier's effect), x share.

Tests, each measured in one primary league and held out in the other (vMLB <-> PPL):
(a) ratings lag: the share of the band's rate miss the realized midseason ratings change explains, and the other league's
    measured ratings decline (``aging_curves.py`` curves_loo ``d``, integrated from the as-of age over the years to the
    midpoint) against the realized one;
(b) stat weight: per band, the stat weight w in [0, 1] (step .05) minimising squared loss of actual against
    path WAR x ((1 - w) tool_war + w stat_war) / peak_war in league X, applied to league Y (loss and bias against HEAD);
(c) usage by age: the band's mean realized share / u in league X applied as a factor to league Y's projections.

    python3 scripts/research/overprojection.py --head agH --armc agC --curves-loo data/baselines/aging3nn/curves_loo --out F
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import sys
from datetime import date
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard_score as ss  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.evaluation import facet_runs as fr  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as prn  # noqa: E402
from statsplusplus.evaluation.service import pitcher_run_space  # noqa: E402

LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
PRIMARY = ("vmlb", "ppl")
BANDS = (("24-26", 24, 26), ("27-29", 27, 29), ("30-32", 30, 32), ("33+", 33, 99), ("all", 0, 99))
ROLES = ("H", "SP")
MIN_N = 15


def _r2(pred: Sequence[float], act: Sequence[float]) -> float:
    return ss.r2(list(pred), list(act)) if len(act) >= 3 else float("nan")


def _cell(pred: Sequence[float], act: Sequence[float]) -> str:
    if not act:
        return "n 0"
    b = st.mean(a - p for a, p in zip(act, pred))
    return f"{b:+.2f} / {_r2(pred, act):.2f}"


class Lg:
    """One league's established rows at HEAD with everything the decomposition needs."""

    def __init__(self, lg: str, head: str, armc: str, loo: Path) -> None:
        self.lg = lg
        ss.NEW = armc
        Lc = ss.League(lg)
        self.proj_c = Lc.proj["new"]
        ss.NEW = head
        self.L = ss.League(lg)
        L = self.L
        self.cfg = L.cfg
        self.run = ss.SC / head / "root" / "data" / lg
        self.ctx = load_evaluation_context(self.run)
        self.scale = self.ctx.ratings_scale
        self.rs = dict(self.ctx.run_space or {})
        self.rpw = float((self.rs.get("anchor") or {}).get("runs_per_win", 9.5))
        self.space = pitcher_run_space(self.ctx)
        self.mov = "hra" if self.space is not None and self.space.movement_tool == "hra" else "mov"
        conn = ss.eng_db("new", lg)
        self.d0 = str(L.asof.execute("SELECT MAX(snapshot_date) FROM ratings").fetchone()[0])
        y = int(self.cfg["out_year"])
        dates = [str(r[0]) for r in L.out.execute("SELECT DISTINCT snapshot_date FROM ratings_history")]
        mids = [d for d in dates if f"{y}-05-15" <= d <= f"{y}-09-15"]
        self.dmid = min(mids, key=lambda d: abs((date.fromisoformat(d) - date(y, 7, 1)).days)) if mids else None
        self.loo = json.loads((loo / f"{lg}.json").read_text())
        rows = ss.established_rows(L)
        self.rows: list[dict[str, Any]] = []
        for r in rows:
            if r["role"] not in ROLES or r["age"] is None:
                continue
            p = r["pid"]
            e = L.ev["new"][p]
            path = [x for x in store.get_path(conn, p) if x.season == y]
            if not path:
                continue
            yv = path[0]
            peak = float(e["peak_war"] or 0)
            tw = None if e["tool_war"] is None else float(e["tool_war"])
            sw = None if e["stat_war"] is None else float(e["stat_war"])
            r = dict(r)
            r.update(peak=peak, tool=tw, stat=sw, path=float(yv.war), rate=float(yv.war_rate) if r["role"] == "H" else float(yv.war),
                     c=self.proj_c.get(p), share=self.share(p, r["role"]))
            r["u"] = (r["path"] / r["rate"]) if r["role"] == "H" and r["rate"] > 0 else 1.0
            r["dr"] = self.ratings_change(p, r["role"])
            r["dr_exp"] = self.expected_change(p, r["role"], int(r["age"]))
            self.rows.append(r)

    # -- playing time --------------------------------------------------------------------------------------------
    def share(self, pid: int, role: str) -> float:
        if self.cfg["scaled"]:
            return 1.0
        y = int(self.cfg["out_year"])
        if role == "H":
            return self.L.o_lines["bat"].get(pid, {}).get(y, {}).get("pa", 0.0) / 600.0
        ip = self.L.o_lines["pit"].get(pid, {}).get(y, {}).get("ip", 0.0)
        return ip / self.exp_ip(pid, role)

    def _ratings(self, conn: Any, pid: int, d: Optional[str]) -> Optional[dict[str, Any]]:
        sql = ("SELECT cntct, gap, pow, eye, speed, stf, mov, ctrl, hra, pbabip, stm FROM "
               + ("latest_ratings WHERE player_id=?" if d is None else "ratings_history WHERE player_id=? AND snapshot_date=?"))
        row = conn.execute(sql, (pid,) if d is None else (pid, d)).fetchone()
        if row is None:
            return None
        return {k: (None if row[i] is None else norm_continuous(row[i], self.scale))
                for i, k in enumerate(("cntct", "gap", "pow", "eye", "speed", "stf", "mov", "ctrl", "hra", "pbabip", "stm"))}

    def exp_ip(self, pid: int, role: str) -> float:
        x = self._ratings(self.L.asof, pid, None) or {}
        if self.space is None:
            return 180.0 if role == "SP" else 65.0
        return max(1.0, float(prn.expected_ip(self.space, role == "SP", x.get("stm"))))

    # -- ratings-implied WAR ---------------------------------------------------------------------------------------
    def hit_war(self, x: dict[str, Any], d_bat: float = 0.0, d_br: float = 0.0) -> Optional[float]:
        fit = self.rs.get("tool_woba_fit")
        if not fit or any(x.get(k) is None for k in ("cntct", "gap", "pow", "eye")):
            return None
        w = fit[0] + fit[1] * x["cntct"] + fit[2] * x["gap"] + fit[3] * x["pow"] + fit[4] * x["eye"]
        bat = w * 600.0 / float(self.rs.get("woba_scale", 1.28)) + d_bat
        br = fr.baserunning_runs({"speed": x.get("speed")}, self.rs.get("br_curve")) + d_br
        return (bat + br) / self.rpw

    def pit_war(self, x: dict[str, Any], role: str, delta: Optional[dict[str, float]] = None) -> Optional[float]:
        if self.space is None or any(x.get(k) is None for k in ("stf", self.mov, "ctrl")):
            return None
        dd = delta or {}
        t = {"stuff": min(80.0, max(20.0, x["stf"] + dd.get("stuff", 0.0))),
             "movement": min(80.0, max(20.0, x[self.mov] + dd.get("movement", 0.0))),
             "control": min(80.0, max(20.0, x["ctrl"] + dd.get("control", 0.0))), "pbabip": x.get("pbabip")}
        return float(prn.peak_war(self.space, t, role == "SP", x.get("stm")))

    def ratings_change(self, pid: int, role: str) -> Optional[float]:
        if self.dmid is None:
            return None
        a = self._ratings(self.L.asof, pid, None)
        b = self._ratings(self.L.out, pid, self.dmid)
        if a is None or b is None:
            return None
        if role == "H":
            wa, wb = self.hit_war(a), self.hit_war(b)
        else:
            if b.get("stm") is None:
                b["stm"] = a.get("stm")
            b["pbabip"] = a.get("pbabip")
            b["stm"] = a.get("stm")
            wa, wb = self.pit_war(a, role), self.pit_war(b, role)
        return None if wa is None or wb is None else wb - wa

    def expected_change(self, pid: int, role: str, age: int) -> Optional[float]:
        """The other league's measured decline from the as-of age over the years to the midpoint, in WAR."""
        if self.dmid is None:
            return None
        yrs = (date.fromisoformat(self.dmid) - date.fromisoformat(self.d0)).days / 365.25
        d = self.loo["d"]
        peak = self.loo["peak"]

        def rate(key: str, pk: int) -> float:
            v = float(d[key].get(str(min(34, max(24, age))), 0.0))
            return 0.0 if age < pk else min(0.0, v)
        a = self._ratings(self.L.asof, pid, None)
        if a is None:
            return None
        if role == "H":
            w0 = self.hit_war(a)
            w1 = self.hit_war(a, rate("bat", peak["bat"]) * yrs, rate("baserunning", peak["baserunning"]) * yrs)
            fld = rate("fielding", peak["fielding"]) * yrs / self.rpw
            return None if w0 is None or w1 is None else w1 - w0 + fld
        pk = peak[role]
        delta = {t: rate(f"P_{t}", pk) * yrs for t in ("stuff", "movement", "control")}
        w0, w1 = self.pit_war(a, role), self.pit_war(a, role, delta)
        return None if w0 is None or w1 is None else w1 - w0


def band(rows: list[dict[str, Any]], role: str, lo: int, hi: int) -> list[dict[str, Any]]:
    return [r for r in rows if r["role"] == role and lo <= int(r["age"]) <= hi]


def scaled(r: dict[str, Any], x: Optional[float]) -> Optional[float]:
    return None if x is None or r["peak"] <= 0.05 else r["path"] * x / r["peak"]


def best_w(rows: list[dict[str, Any]]) -> Optional[float]:
    rr = [r for r in rows if r["tool"] is not None and r["stat"] is not None and r["peak"] > 0.05]
    if len(rr) < MIN_N:
        return None
    best = None
    for i in range(21):
        w = i / 20
        loss = sum((r["actual"] - r["path"] * ((1 - w) * r["tool"] + w * r["stat"]) / r["peak"]) ** 2 for r in rr)
        if best is None or loss < best[0]:
            best = (loss, w)
    return best[1] if best else None


def section(head: str, armc: str, loo: Path) -> list[str]:
    lgs = {lg: Lg(lg, head, armc, loo) for lg, _ in LEAGUES}
    out = ["# Step 1: established-player over-projection (report only)", "",
           "Definitions in the header of `overprojection.py`. As-of caveat (STATUS §3a): the as-of copies carry the later "
           "fielding and listed positions. Cells: bias (actual - projected) / R^2; cells with n < 15 are reported, not read.", ""]
    for lg, label in LEAGUES:
        L = lgs[lg]
        out += [f"## {label} (scored season {L.cfg['out_year']}; as-of {L.d0}; midseason ratings snapshot {L.dmid or 'none'})", "",
                "| role | band | n | (i) HEAD path WAR | (ii) tool_war | (iii) stat_war | (iv) blend (peak_war) | (v) arm C |",
                "|---|---|---|---|---|---|---|---|"]
        for role in ROLES:
            for lab, lo, hi in BANDS:
                rr = band(L.rows, role, lo, hi)
                act = [r["actual"] for r in rr]
                cells = [_cell([r["path"] for r in rr], act)]
                for key in ("tool", "stat", "peak"):
                    sub = [(scaled(r, r[key]), r["actual"]) for r in rr]
                    sub = [(p, a) for p, a in sub if p is not None]
                    cells.append(_cell([p for p, _ in sub], [a for _, a in sub]) + f" (n {len(sub)})")
                sub = [(r["c"], r["actual"]) for r in rr if r["c"] is not None]
                cells.append(_cell([p for p, _ in sub], [a for _, a in sub]))
                out.append(f"| {role} | {lab} | {len(rr)}{'' if len(rr) >= MIN_N else ' (not read)'} | " + " | ".join(cells) + " |")
        out.append("")
        out += ["Decomposition of HEAD's mean miss (WAR per player): bias = usage + rate; within rate, the realized ratings "
                "change to the midseason snapshot and HEAD's built-in aging change (both x share):", "",
                "| role | band | n | bias | usage | rate | mean share / u | ratings change (realized) | HEAD built-in change | "
                "other league's expected change | rate left after the realized ratings change |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for role in ROLES:
            for lab, lo, hi in BANDS:
                rr = band(L.rows, role, lo, hi)
                if not rr:
                    continue
                bias = st.mean(r["actual"] - r["path"] for r in rr)
                usage = st.mean(r["rate"] * (r["share"] - r["u"]) for r in rr)
                rate = bias - usage
                sh = st.mean(r["share"] for r in rr)
                u = st.mean(r["u"] for r in rr)
                drs = [r["dr"] * r["share"] for r in rr if r["dr"] is not None]
                dex = [r["dr_exp"] * r["share"] for r in rr if r["dr_exp"] is not None]
                built = st.mean((r["rate"] - r["peak"]) * r["share"] for r in rr)
                dr_m = st.mean(drs) if drs else float("nan")
                out.append(f"| {role} | {lab} | {len(rr)} | {bias:+.2f} | {usage:+.2f} | {rate:+.2f} | {sh:.2f} / {u:.2f} | "
                           + (f"{dr_m:+.2f} (n {len(drs)})" if drs else "not measurable") + f" | {built:+.2f} | "
                           + (f"{st.mean(dex):+.2f}" if dex else "-") + " | "
                           + (f"{rate - dr_m:+.2f}" if drs else "-") + " |")
        out.append("")
    # tests held out
    out += ["## Held-out tests (vMLB <-> PPL)", ""]
    out += ["### (a) ratings lag", "",
            "Realized midseason ratings change against the rate miss (from the decomposition), and the other league's measured "
            "decline against the realized one, per band. PPL's scored season (1953) has no midseason snapshot (1953-05-04, then "
            "the engine-switch gap to 1954-02-08), so PPL cannot test it; the vMLB reading has no held-out counterpart.", ""]
    out += ["### (b) stat weight (best w in league X, applied to league Y; loss = mean squared error)", "",
            "| role | band | w* vMLB | w* PPL | vMLB loss: HEAD -> PPL's w* (bias) | PPL loss: HEAD -> vMLB's w* (bias) |", "|---|---|---|---|---|---|"]
    for role in ROLES:
        for lab, lo, hi in BANDS:
            ws = {lg: best_w(band(lgs[lg].rows, role, lo, hi)) for lg in PRIMARY}
            cells = []
            for lg, other in (("vmlb", "ppl"), ("ppl", "vmlb")):
                rr = [r for r in band(lgs[lg].rows, role, lo, hi) if r["tool"] is not None and r["stat"] is not None and r["peak"] > 0.05]
                w = ws[other]
                if not rr or w is None:
                    cells.append("-")
                    continue
                h = [r["actual"] - r["path"] for r in rr]
                n_ = [r["actual"] - r["path"] * ((1 - w) * r["tool"] + w * r["stat"]) / r["peak"] for r in rr]
                cells.append(f"{st.mean(x * x for x in h):.2f} ({st.mean(h):+.2f}) -> {st.mean(x * x for x in n_):.2f} "
                             f"({st.mean(n_):+.2f}) (n {len(rr)})")
            out.append(f"| {role} | {lab} | {ws['vmlb'] if ws['vmlb'] is not None else '-'} | "
                       f"{ws['ppl'] if ws['ppl'] is not None else '-'} | " + " | ".join(cells) + " |")
    out += ["", "### (c) usage by age (league X's mean share / u in the band, applied to league Y as a factor)", "",
            "| role | band | factor vMLB | factor PPL | vMLB bias / R^2: HEAD -> PPL's factor | PPL: HEAD -> vMLB's factor |",
            "|---|---|---|---|---|---|"]
    for role in ROLES:
        for lab, lo, hi in BANDS:
            fac = {}
            for lg in PRIMARY:
                rr = [r for r in band(lgs[lg].rows, role, lo, hi) if r["u"] > 0]
                fac[lg] = st.mean(r["share"] / r["u"] for r in rr) if len(rr) >= MIN_N else None
            cells = []
            for lg, other in (("vmlb", "ppl"), ("ppl", "vmlb")):
                rr = band(lgs[lg].rows, role, lo, hi)
                f_ = fac[other]
                if not rr or f_ is None:
                    cells.append("-")
                    continue
                act = [r["actual"] for r in rr]
                cells.append(f"{_cell([r['path'] for r in rr], act)} -> {_cell([r['path'] * f_ for r in rr], act)} (n {len(rr)})")
            out.append(f"| {role} | {lab} | " + " | ".join("-" if fac[lg] is None else f"{fac[lg]:.2f}" for lg in PRIMARY)
                       + " | " + " | ".join(cells) + " |")
    out.append("")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--head", default="agH")
    ap.add_argument("--armc", default="agC")
    ap.add_argument("--curves-loo", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--ppl-year", type=int, default=None,
                    help="score PPL in this season (STATUS 3pp: 1954 / 1955 from the 1953-04 copy; survivors with a stored "
                         "path year in that season only)")
    a = ap.parse_args()
    if a.ppl_year is not None:
        ss.CFG["ppl"] = {**ss.CFG["ppl"], "out_year": a.ppl_year, "k": a.ppl_year - 1953}
    a.out.write_text("\n".join(section(a.head, a.armc, a.curves_loo)) + "\n")
    print(a.out, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
