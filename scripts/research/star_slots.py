#!/usr/bin/env python3
"""Draft slot as an absolute calibration yardstick for the top end (report only; finalization STATUS 3jj, round 2).

* ``realized``  stars (definition (ii), by age 27) and star-or-regular by draft-slot band, with censoring handled by a survival estimate.
* ``model``     the model's mean P(star by 27) from each engine's outcome distribution for recent picks in the same bands, the ratio
                realized / model with a CI, the pre-declared reading, and where Griffin sits.
* ``inside``    what separates stars from non-stars inside slots 1-30 (descriptive).

Both engines are read from frozen copies (HEAD ``--head``, row engine ``--rows``); the row engine needs the wip code, so run under
``STAR_SRC=<wip src>``. Realized outcomes come from the stats, players and ratings tables of ``--gold``. Nothing is tuned.

    STAR_SRC=<wip src> python3 scripts/research/star_slots.py --head golden-pos-H2 --rows golden-hp5 --out data/baselines/startrace
"""
from __future__ import annotations

import argparse
import math
import random
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import star_trace as tr  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

BASE = tr.BASE
BANDS = ((1, 5), (6, 15), (16, 30), (31, 60), (61, 150), (151, 300), (301, 99999))
STAR_WAR, REG_WAR = 4.2, 2.0
N_BOOT = 400
LEAGUES = tr.LEAGUES


def band_name(b: tuple[int, int]) -> str:
    return f"{b[0]}+" if b[1] > 9999 else f"{b[0]}-{b[1]}"


def in_band(ov: int, b: tuple[int, int]) -> bool:
    return b[0] <= ov <= b[1]


def km(rows: list[dict[str, Any]], key: str) -> float:
    """Survival-style P(achieved by 27): at each age a = 19..27, the hazard among players observed through a and not yet achieved."""
    surv = 1.0
    for a in range(19, 28):
        risk = [r for r in rows if r["obs"] >= a and (r[key] is None or r[key] >= a)]
        if not risk:
            continue
        ev = sum(1 for r in risk if r[key] == a)
        surv *= 1 - ev / len(risk)
    return 1 - surv


def pct(v: float) -> str:
    return "-" if v != v else f"{v:.1%}"


def ci(xs: list[float]) -> tuple[float, float]:
    xs = sorted(x for x in xs if x == x)
    if not xs:
        return (float("nan"), float("nan"))
    return xs[int(0.05 * (len(xs) - 1))], xs[int(0.95 * (len(xs) - 1))]


def boot(rows: list[dict[str, Any]], f: Any, seed: int) -> list[float]:
    rnd = random.Random(seed)
    n = len(rows)
    return [f([rows[rnd.randrange(n)] for _ in range(n)]) for _ in range(N_BOOT)] if n else []


# ---------------------------------------------------------------------------
# Step 1
# ---------------------------------------------------------------------------

def realized(Ls: dict[str, Any], coh: dict[str, list[dict[str, Any]]]) -> dict[tuple[str, str, int], dict[str, Any]]:
    out: dict[tuple[str, str, int], dict[str, Any]] = {}
    md = ["# Realized star and regular rates by draft slot", "",
          "Cohort: drafted players with an overall pick, age <= 21 at entry (draft year minus birth year), at least one stat row, draft year after the "
          "first stats year and at least two seasons before the latest complete season, observed through age >= 21. Outcome: definition (ii) "
          "(3-season mean WAR >= 4.2 over >= 2 qualified seasons) at any season at age <= 27 (S); regular = mean 2.0-4.2 (SR = star or regular). "
          "Censoring: 'observed through a' = the latest complete season is at age >= a. `simple` = the rate among players observed through 27. "
          "`survival` = Kaplan-Meier style: for each age a = 19..27 the share first achieving at a among players observed through a and not yet "
          "achieved; the product gives P(achieved by 27) using every player's observed years (so players observed through 23 and 25 contribute "
          "their early hazards). 90% CI: Wilson for `simple`, player bootstrap (400) for `survival`.", ""]
    for lg, label in LEAGUES:
        for k in ("H", "P"):
            md += [f"## {label} {'hitters' if k == 'H' else 'pitchers'}", "",
                   "| slot | n | obs 27 / 25 / 23 | S simple (n27) | S survival [90% CI] | SR simple | SR survival [90% CI] |", "|---|---|---|---|---|---|---|"]
            for i, b in enumerate(BANDS):
                rows = [r for r in coh[lg] if r["k"] == k and r["drafted"] and in_band(r["ov"], b)]
                o27 = [r for r in rows if r["obs"] >= 27]
                s27 = sum(1 for r in o27 if r["ageS"] is not None)
                r27 = sum(1 for r in o27 if r["ageR"] is not None)
                ks, kr = km(rows, "ageS"), km(rows, "ageR")
                lo_s, hi_s = ci(boot(rows, lambda x: km(x, "ageS"), 11 + i))
                lo_r, hi_r = ci(boot(rows, lambda x: km(x, "ageR"), 31 + i))
                out[(lg, k, i)] = dict(n=len(rows), ks=ks, kr=kr, ks_boot=boot(rows, lambda x: km(x, "ageS"), 51 + i), simple_s=(s27, len(o27)))
                a, c = tr.wilson(s27, len(o27)), tr.wilson(r27, len(o27))
                md.append(f"| {band_name(b)} | {len(rows)} | {len(o27)} / {sum(1 for r in rows if r['obs'] >= 25)} / {sum(1 for r in rows if r['obs'] >= 23)} | "
                          f"{pct(s27 / len(o27)) if o27 else '-'} ({s27}/{len(o27)}) [{a[0]:.0%}-{a[1]:.0%}] | {pct(ks)} [{pct(lo_s)}-{pct(hi_s)}] | "
                          f"{pct(r27 / len(o27)) if o27 else '-'} ({r27}) [{c[0]:.0%}-{c[1]:.0%}] | {pct(kr)} [{pct(lo_r)}-{pct(hi_r)}] |")
            md.append("")
    md.append("PPL: the draft record starts in 1949, so the cohort has too few stars to read (counts above).")
    return out, md  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Step 2
# ---------------------------------------------------------------------------

class Engine:
    def __init__(self, kind: str, golden: str, lg: str) -> None:
        self.kind, self.lg = kind, lg
        self.dir = BASE / golden / lg
        self.ctx = load_evaluation_context(self.dir)
        self.conn = tr.ro(self.dir / "league.db")
        self.recs = {int(r["player_id"]): r for r in store.evaluation_records(self.conn)}
        self.lr = {int(r["player_id"]): r for r in self.conn.execute(
            "SELECT player_id, composite_score c, ceiling_score e, tool_only_score t, COALESCE(NULLIF(ovr, ''), composite_score) o, COALESCE(NULLIF(pot, ''), ceiling_score) po FROM latest_ratings")}
        rs = self.ctx.run_space or {}
        self.cm, self.anchor = rs.get("comp_mapping"), rs.get("anchor")
        self.tables: Any = None
        if kind == "rows":
            from statsplusplus.evaluation.service import hitter_path_tables
            self.tables = hitter_path_tables(self.ctx)

    def p(self, pid: int) -> Optional[tuple[float, float]]:
        """The outcome distribution's probabilities; a player without one counts at his expected peak WAR (a point)."""
        v = self._p_dist(pid)
        if v is not None:
            return v
        r = self.recs.get(pid)
        if r is None or r["peak_war"] is None:
            return None
        w = float(r["peak_war"])
        return (1.0 if w >= STAR_WAR else 0.0, 1.0 if w >= REG_WAR else 0.0)

    def _p_dist(self, pid: int) -> Optional[tuple[float, float]]:
        """(P(peak WAR >= 4.2), P(peak WAR >= 2.0)) from the player's outcome distribution."""
        r = self.recs.get(pid)
        if r is None:
            return None
        if r["bucket"] in ("SP", "RP"):
            pts = store.get_outcome_points(self.conn, pid)
            if pts is None:
                return None
            q = pts[2]
            return sum(1 for v in q if v >= STAR_WAR) / len(q), sum(1 for v in q if v >= REG_WAR) / len(q)
        if r["fv_if_works"] is None:
            return None
        if self.kind == "beta":
            from statsplusplus.data.prospect_valuation import _stored_hitter_inputs
            inp = _stored_hitter_inputs(self.conn, self.ctx, pid)
            d = inp["dist"] if inp else None
            if d is None:
                return None
            pts = d.points(256)
            if d.is_point_mass:
                pts = [(1.0, d.floor_war)]
            tot = sum(w for w, _ in pts)
            return (sum(w for w, v in pts if v >= STAR_WAR) / tot, sum(w for w, v in pts if v >= REG_WAR) / tot)
        from statsplusplus.evaluation.outcome_dist import hitter_path_outcome
        from statsplusplus.evaluation.pitcher_dist import table_for
        x = self.lr.get(pid)
        if x is None or x["t"] is None or not self.cm or not self.anchor:
            return None
        t, ceil = float(x["t"]), float(r["ceiling"])
        d = hitter_path_outcome(t, ceil, r["bucket"], table_for(self.tables, int(r["age"]), (max(0.0, ceil - t),)),
                                self.ctx.weights.outcome_prior, self.cm, self.anchor)
        tot = sum(d.weights)
        return (sum(w for w, v in zip(d.weights, d.values) if v >= STAR_WAR) / tot, sum(w for w, v in zip(d.weights, d.values) if v >= REG_WAR) / tot)


def entry_snaps(L: Any) -> dict[int, tuple[str, float, float]]:
    out: dict[int, tuple[str, float, float]] = {}
    for r in L.conn.execute("SELECT player_id, snapshot_date d, ovr c, pot e, composite_score c2, ceiling_score e2 FROM ratings_history ORDER BY snapshot_date"):
        pid = int(r["player_id"])
        if pid not in out:
            for a, b in ((r["c"], r["e"]), (r["c2"], r["e2"])):   # the game's grades; composite / ceiling in a league without them
                try:
                    out[pid] = (r["d"], float(a), float(b))
                    break
                except (TypeError, ValueError):
                    continue
    return out


def recent_picks(L: Any) -> tuple[list[int], dict[int, tuple[str, float, float]], list[int]]:
    snaps = entry_snaps(L)
    ids = []
    years: set[int] = set()
    for pid, p in L.p.items():
        if (p["draft_year"] > 0 and p["ov"] > 0 and p["dprim"] and p["by"] is not None and pid in snaps
                and p["draft_year"] - p["by"] <= 21):
            sy = int(snaps[pid][0][:4])
            if p["draft_year"] - 1 <= sy <= p["draft_year"]:
                ids.append(pid)
                years.add(p["draft_year"])
    return ids, snaps, sorted(years)


def model_view(Ls: dict[str, Any], real: dict[tuple[str, str, int], dict[str, Any]], a: Any, real_rows: dict[str, list[dict[str, Any]]]) -> list[str]:
    md = ["# The model's view of recent picks by draft slot, and the realized / model ratio", "",
          "Players: picks in the draft years that have an entry ratings snapshot (the earliest `ratings_history` row dated in the draft year or the year "
          "before it), age <= 21 at the draft, still in the stored evaluation. Entry = that snapshot's OOTP overall / potential (the game's own grades; our composite is not stored for the earliest snapshots and older rows sit on older model scales); now = the latest ratings. "
          " P(star) = the share of the player's outcome distribution (peak WAR at 27, no noise) at or above 4.2 WAR, P(SR) at or above "
          "2.0; hitters without a distribution and pitchers without stored points are left out (counts shown). Realized = the survival estimate of the "
          "previous report. Ratio = realized / model mean, 90% CI by bootstrapping both sides; a model mean under 0.5% is floored at 0.5% (the ratio is then a lower bound, marked >=).", "",
          "Definitional differences: (1) the model is the distribution of talent-peak WAR at the end of development (age 27), a single level with no "
          "season noise; the realized star is a 3-season mean over qualified seasons at any age <= 27, so it includes luck and playing-time selection "
          "(two qualified seasons, 300 PA / 100 IP); (2) the realized window is every season to 27, the model's is the 27 value only; (3) the model's "
          "players are recent picks aged 18-22 evaluated now, the realized ones are the 2020-2031 drafts; (4) both engines see the same current ratings; "
          "(5) the WAR scale is OOTP's for realized and the league's anchor for the model.", ""]
    readings: dict[tuple[str, str, str], dict[str, float]] = defaultdict(dict)
    griffin_rows: list[str] = []
    for lg, label in LEAGUES:
        L = Ls[lg]
        ids, snaps, years = recent_picks(L)
        eng = {"HEAD": Engine("beta", a.head, lg), "rows": Engine("rows", a.rows, lg)}
        md += [f"## {label}: draft years {years}, {len(ids)} picks with an entry snapshot", ""]
        for k, kn in (("H", "hitters"), ("P", "pitchers")):
            md += [f"### {label} {kn}", "",
                   "| slot | n (with P) | entry ovr / pot mean (range) | now ovr / pot mean | engine | mean P(star by 27) [CI] | mean P(SR) | FV | If it works | Star % | realized S survival | ratio S [90% CI] |",
                   "|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for i, b in enumerate(BANDS):
                sel = [p for p in ids if L.typ(p) == k and in_band(L.p[p]["ov"], b)]
                if not sel:
                    continue
                en = [snaps[p] for p in sel]
                cur = [eng["HEAD"].lr.get(p) for p in sel if eng["HEAD"].lr.get(p) is not None]
                for ename, e in eng.items():
                    ps = [(p, e.p(p)) for p in sel]
                    ps = [(p, v) for p, v in ps if v is not None]
                    if not ps:
                        continue
                    pst = [v[0] for _, v in ps]
                    psr = [v[1] for _, v in ps]
                    rs = [e.recs[p] for p, _ in ps]
                    rng = random.Random(7 + i)
                    mb = [st.mean(rng.choice(pst) for _ in pst) for _ in range(N_BOOT)]
                    rl = real[(lg, k, i)]
                    rb = rl["ks_boot"]
                    FLOOR = 0.005
                    ratios = [x / max(m, FLOOR) for x, m in zip(rb, mb)]
                    ratio = rl["ks"] / max(st.mean(pst), FLOOR)
                    lo, hi = ci(ratios)
                    readings[(lg, k, ename)][band_name(b)] = ratio
                    md.append(
                        f"| {band_name(b)} | {len(sel)} ({len(ps)}) | {st.mean(x[1] for x in en):.0f} ({min(x[1] for x in en):.0f}-{max(x[1] for x in en):.0f}) / "
                        f"{st.mean(x[2] for x in en):.0f} ({min(x[2] for x in en):.0f}-{max(x[2] for x in en):.0f}) | "
                        f"{st.mean(c['o'] for c in cur):.0f} / {st.mean(c['po'] for c in cur):.0f} | {ename} | {st.mean(pst):.1%} [{ci(mb)[0]:.1%}-{ci(mb)[1]:.1%}] | "
                        f"{st.mean(psr):.1%} | {st.mean(r['fv'] or 0 for r in rs):.1f} | {st.mean(r['fv_if_works'] or 0 for r in rs):.1f} | "
                        f"{st.mean(r['star_pct'] or 0 for r in rs):.1f} | {pct(rl['ks'])} | {('>=' if st.mean(pst) < FLOOR else '')}{ratio:.2f} [{lo:.2f}-{hi:.2f}] |")
            md.append("")
        # Griffin
        if lg == "emlb":
            gp = 57516
            for ename, e in eng.items():
                r = e.recs.get(gp)
                x = e.lr.get(gp)
                pv = e.p(gp)
                griffin_rows.append(f"| {ename} | {x['c']:.0f} / {x['e']:.0f} (OOTP {x['o']:.0f} / {x['po']:.0f}) | {r['fv'] if r else '-'} | {r['fv_continuous']:.1f} | {r['fv_if_works']:.1f} | "
                                    f"{r['star_pct']:.1f} | {('%.1f%% / %.1f%%' % (pv[0] * 100, pv[1] * 100)) if pv else '-'} |")
    md += ["## Expected stars per draft class (all bands together)", "",
           "Realized-equivalent = sum over slot bands of (cohort picks x survival estimate of the band) per entry year; model = the sum of P(star by 27) "
           "over the recent picks that have a distribution, per draft year. The cohorts differ (see the definitional list), so this is an "
           "order-of-magnitude check of the whole tail.", "",
           "| league | type | engine | model: sum P(star) per class | realized-equivalent per class | realized-equivalent / model |", "|---|---|---|---|---|---|"]
    for lg, label in LEAGUES:
        L = Ls[lg]
        ids, snaps, years = recent_picks(L)
        for k in ("H", "P"):
            ey = {r["E"] for r in real_rows[lg] if r["k"] == k}
            ny = max(1, len(ey))
            realized_eq = sum(real[(lg, k, i)]["n"] * real[(lg, k, i)]["ks"] for i in range(len(BANDS))) / ny
            for ename, kind, gold in (("HEAD", "beta", a.head), ("rows", "rows", a.rows)):
                e = Engine(kind, gold, lg)
                ps = [e.p(p) for p in ids if L.typ(p) == k]
                tot_p = sum(v[0] for v in ps if v is not None) / max(1, len(years))
                md.append(f"| {label} | {k} | {ename} | {tot_p:.2f} | {realized_eq:.2f} | {realized_eq / max(tot_p, 0.01):.1f} |")
    md += ["## Pre-declared reading (realized survival / model, star by 27; bands 1-5 and 6-15)", "",
           "Hitters: ratio >= 2 in vMLB and >= 1.5 in eMLB -> top tail too thin for elite entrants; within 0.67-1.5 in both -> calibrated at the top; "
           "otherwise mixed. The same reading is applied to pitchers.", "",
           "| type | engine | vMLB 1-5 | vMLB 6-15 | eMLB 1-5 | eMLB 6-15 | reading |", "|---|---|---|---|---|---|---|"]
    for k in ("H", "P"):
        for ename in ("HEAD", "rows"):
            v = {(lg, b): readings[(lg, k, ename)].get(b, float("nan")) for lg in ("vmlb", "emlb") for b in ("1-5", "6-15")}
            vm = [v[("vmlb", "1-5")], v[("vmlb", "6-15")]]
            em = [v[("emlb", "1-5")], v[("emlb", "6-15")]]
            ok_all = all(x == x for x in vm + em)
            if ok_all and all(x >= 2 for x in vm) and all(x >= 1.5 for x in em):
                rd = "top tail too thin"
            elif ok_all and all(0.67 <= x <= 1.5 for x in vm + em):
                rd = "calibrated at the top"
            else:
                rd = "mixed"
            md.append(f"| {'hitters' if k == 'H' else 'pitchers'} | {ename} | {v[('vmlb', '1-5')]:.2f} | {v[('vmlb', '6-15')]:.2f} | {v[('emlb', '1-5')]:.2f} | {v[('emlb', '6-15')]:.2f} | {rd} |")
    md += ["", "## Griffin (eMLB 57516, undrafted; frozen copy 42 / 70, live copy 73)", "",
           "| engine | frozen current / potential | FV | fv_continuous | If it works | Star % | P(star) / P(SR) from the distribution |", "|---|---|---|---|---|---|---|"] + griffin_rows
    # who his ratings resemble
    L = Ls["emlb"]
    ids, snaps, _ = recent_picks(L)
    near = sorted(((abs(snaps[p][1] - 35) / 4 + abs(snaps[p][2] - 72) / 4, p) for p in ids if L.typ(p) == "H"))[:12]
    md += ["", "Entry snapshots closest to Griffin's frozen overall / potential 35 / 72 (our composite 42 / ceiling 70) among eMLB hitter picks (distance in 4-point units), and the slot each was taken at:", "",
           "| player | slot | entry ovr / pot | now ovr / pot | P(star) HEAD |", "|---|---|---|---|---|"]
    e0 = Engine("beta", a.head, "emlb")
    for d, p in near:
        x = e0.lr.get(p)
        pv = e0.p(p)
        md.append(f"| {L.p[p]['name']} ({p}) | {L.p[p]['ov']} | {snaps[p][1]:.0f} / {snaps[p][2]:.0f} | "
                  f"{('%.0f / %.0f' % (x['o'], x['po'])) if x else '-'} | {('%.1f%%' % (pv[0] * 100)) if pv else '-'} |")
    sl = [L.p[p]["ov"] for d, p in near]
    md.append(f"\nSlots of those 12: median {st.median(sl):.0f}, range {min(sl)}-{max(sl)}.")
    return md


# ---------------------------------------------------------------------------
# Step 3
# ---------------------------------------------------------------------------

def diff_prop(a: list[int], b: list[int]) -> str:
    if not a or not b:
        return "n/a"
    p1, p2 = sum(a) / len(a), sum(b) / len(b)
    se = math.sqrt(p1 * (1 - p1) / len(a) + p2 * (1 - p2) / len(b))
    d = p1 - p2
    return f"{p1:.0%} ({sum(a)}/{len(a)}) vs {p2:.0%} ({sum(b)}/{len(b)}): {d:+.0%} [{d - 1.645 * se:+.0%}, {d + 1.645 * se:+.0%}]"


def diff_mean(a: list[float], b: list[float]) -> str:
    if len(a) < 2 or len(b) < 2:
        return "n/a"
    se = math.sqrt(st.variance(a) / len(a) + st.variance(b) / len(b))
    d = st.mean(a) - st.mean(b)
    return f"{st.mean(a):.2f} (n {len(a)}) vs {st.mean(b):.2f} (n {len(b)}): {d:+.2f} [{d - 1.645 * se:+.2f}, {d + 1.645 * se:+.2f}]"


def inside(coh: dict[str, list[dict[str, Any]]]) -> list[str]:
    md = ["# What separates the stars inside draft slots 1-30 (descriptive)", "",
          "Cohort of the signals report (drafted, age <= 21 at entry, observed through >= 24). Star = definition (ii) by 27. Differences: stars minus "
          "non-stars with a 90% normal interval. No hold-out claim beyond those in STATUS 3jj.", ""]
    for lg, label in (LEAGUES[0], LEAGUES[2], LEAGUES[1]):   # vMLB, eMLB (ref), PPL (too few stars)
        for k, kn in (("H", "hitters"), ("P", "pitchers")):
            rows = [r for r in coh[lg] if r["k"] == k and r["drafted"] and r["ov"] <= 30]
            s = [r for r in rows if r["out"] == "S"]
            n = [r for r in rows if r["out"] != "S"]
            md += [f"## {label} {kn}: {len(rows)} picks in slots 1-30, {len(s)} stars", "", "| measure | stars vs non-stars: difference [90% CI] |", "|---|---|"]
            md.append(f"| entry age (years) | {diff_mean([float(r['ea']) for r in s], [float(r['ea']) for r in n])} |")
            for age in (19, 20, 21):
                for lab, f in (("at AA or higher", lambda r, a=age: r.get(f'prod{a}', '').endswith('AA+')),
                               ("production band 'hi'", lambda r, a=age: r.get(f'prod{a}', '').startswith('hi'))):
                    sa = [int(f(r)) for r in s if f"prod{age}" in r]
                    na = [int(f(r)) for r in n if f"prod{age}" in r]
                    md.append(f"| age {age}: {lab}, among those with a qualifying season | {diff_prop(sa, na)} |")
            md.append(f"| full-time at 21 | {diff_prop([int(r.get('pt21') == 'full') for r in s if 'pt21' in r], [int(r.get('pt21') == 'full') for r in n if 'pt21' in r])} |")
            md.append(f"| work ethic H | {diff_prop([int(r['we'] == 'H') for r in s if 'we' in r], [int(r['we'] == 'H') for r in n if 'we' in r])} |")
            md.append(f"| drafted in slots 1-5 | {diff_prop([int(r['ov'] <= 5) for r in s], [int(r['ov'] <= 5) for r in n])} |")
            md.append("")
    return md


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default="golden-hp5")
    ap.add_argument("--head", default="golden-pos-H2")
    ap.add_argument("--rows", default="golden-hp5")
    ap.add_argument("--out", default=str(BASE / "startrace"))
    ap.add_argument("--sections", nargs="*", default=["realized", "model", "inside"])
    a = ap.parse_args()
    out = Path(a.out)
    Ls = {lg: tr.League(a.gold, lg) for lg, _ in LEAGUES}
    coh21 = {lg: tr.cohort(Ls[lg], 21) for lg, _ in LEAGUES}
    real, rmd = realized(Ls, coh21)  # type: ignore[misc]
    if "realized" in a.sections:
        (out / "slots_realized.md").write_text("\n".join(rmd) + "\n")
        print("wrote slots_realized.md")
    if "model" in a.sections:
        (out / "slots_model.md").write_text("\n".join(model_view(Ls, real, a, coh21)) + "\n")
        print("wrote slots_model.md")
    if "inside" in a.sections:
        (out / "slots_inside.md").write_text("\n".join(inside({lg: tr.cohort(Ls[lg], 24) for lg, _ in LEAGUES})) + "\n")
        print("wrote slots_inside.md")


if __name__ == "__main__":
    main()
