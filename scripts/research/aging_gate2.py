#!/usr/bin/env python3
"""Item 1 + additive aging: held-out report over several horizons and the pre-declared rule (report only; finalization STATUS
3pp Step 2).

Held out: the as-of engine runs of ``scorecard_build.py`` (``data/baselines/scorecard/<run>/root/data/<league>``), one per
arm, scored against the following seasons of ``data/baselines/baseline-s112/frozen`` (the §3a caveat: the as-of copies carry
the later fielding and listed positions). Horizons: vMLB 2034 (path index 1; the as-of state year is 2033), PPL 1953 / 1954 /
1955 (path indices 0 / 1 / 2 from the 1953-04-10 copy), eMLB 2034 (reference, partial and rescaled). The projection is the
captured per-year WAR (``year1_war.json``: the first three projected seasons' WAR with the control period extended to three
years, so a short contract does not drop a player; the same WAR as the stored path where the path exists). Population: players
MLB-level at the as-of date in every arm's run, role at the as-of date (``scorecard_score.League.role``), a qualifying line in
the scored season (hitters >= 130 PA, pitchers >= 30 IP; eMLB 80 / 15, rescaled), so later horizons hold survivors only. Age
band = age at the as-of date. Cells with n < 15 are reported, not read.

Rule (STATUS 3pp; applied to each arm against H): (a) |bias| shrinks for hitters and SP at 27-29 and 30-32 in vMLB 2034 and
PPL 1954 and 1955 (readable cells); (b) R^2 not worse by more than .02 in any readable cell; (c) no readable cell's bias
crosses zero by more than its current magnitude; (d) FV unchanged; (e) the all-ages hitter bias in vMLB 2034 and in PPL (every
PPL horizon) moves toward 0. Golden effects through ``aging_gate.golden`` (columns H / second arm / third arm) and V-5 (hitter
: pitcher prospect surplus at equal FV 45 / 50 / 55, org prospects with stat confidence < 0.5).

    python3 scripts/research/aging_gate2.py --asof agH agR agRA --golden golden-agH golden-agR golden-agRA --out F

``--rule qq`` applies the STATUS 3qq rule; ``--rule uu`` applies the same conditions to season-level scoring (STATUS 3uu):
every realized WAR (every arm, league, season, role) x L(ref) / L(scored season), L = the league's WAR per 600 PA (hitters,
all MLB batting lines) or per 9 IP (pitchers, blended WAR) in the later frozen copy, ref = the as-of state year - 1; the stored
predictions are reused. Each failing cell is listed with its n and the 90% CI of its R^2 difference against H.
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import statistics as st
import zlib
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import aging_gate as ag  # noqa: E402
import scorecard_score as ss  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

HORIZONS = (("vmlb", "vMLB", 2034, 1), ("ppl", "PPL", 1953, 0), ("ppl", "PPL", 1954, 1), ("ppl", "PPL", 1955, 2),
            ("emlb", "eMLB (ref)", 2034, 1))
RULE_H = (("vmlb", 2034), ("ppl", 1954), ("ppl", 1955))
BANDS = (("24-26", 24, 26), ("27-29", 27, 29), ("30-32", 30, 32), ("33+", 33, 99), ("all", 0, 99))
ROLES = ("H", "SP", "RP")
MIN_READ = 15
ORG = ("Rookie", "A-Short", "A", "AA", "AAA")


def _year1(run: str, lg: str) -> dict[int, list[float]]:
    raw = json.loads((ss.SC / run / "root" / "data" / lg / "year1_war.json").read_text())
    return {int(p): [float(x) for x in w] for p, w in raw.items()}


def league_levels(lg: str) -> dict[tuple[str, int], float]:
    """League WAR level per season from the later frozen copy (STATUS 3uu): hitters = 600 x sum batting WAR / sum PA over all
    MLB batting lines; pitchers = 9 x sum blended pitching WAR / sum IP over all MLB pitching lines."""
    c = ss.ro(ss.OUT / lg / "league.db")
    lev: dict[tuple[str, int], float] = {}
    for y, pa, w in c.execute("SELECT year, SUM(pa), SUM(war) FROM mlb_batting_stats WHERE split_id=1 GROUP BY 1"):
        if pa:
            lev[("H", int(y))] = 600.0 * float(w or 0) / float(pa)
    for y, outs, w in c.execute("SELECT year, SUM(outs), SUM((war + COALESCE(ra9war, war)) / 2.0) FROM mlb_pitching_stats "
                                "WHERE split_id=1 GROUP BY 1"):
        if outs:
            lev[("P", int(y))] = 27.0 * float(w or 0) / float(outs)
    c.close()
    return lev


def season_factor(lev: dict[tuple[str, int], float], ref: int, year: int, role: str) -> float:
    """Realized WAR x level(reference season) / level(scored season); reference = the as-of state year - 1."""
    k = "H" if role == "H" else "P"
    return lev[(k, ref)] / lev[(k, year)]


def heldout(runs: list[str], labels: list[str], season_level: bool = False,
            cells: dict[tuple[Any, ...], list[tuple[float, list[float]]]] | None = None
            ) -> tuple[list[str], dict[tuple[Any, ...], tuple[float, float, int]]]:
    res: dict[tuple[Any, ...], tuple[float, float, int]] = {}
    out = ["## Held out: established players' next-season WAR by horizon", "",
           "Cells: bias (actual - projected) per arm " + " -> ".join(labels) + "; R^2 per arm; n (not read when n < 15). "
           "As-of caveat (STATUS §3a): later fielding and listed positions.", ""]
    if season_level:
        out += ["Season-level scoring (STATUS 3uu): realized WAR x L(ref) / L(scored season); L = league WAR per 600 PA "
                "(hitters, all MLB batting lines) or per 9 IP (pitchers, blended WAR), from the later frozen copy; ref = the "
                "as-of state year - 1 (vMLB 2032, PPL 1952, eMLB 2032). Projections are the stored ones (no rebuild).", "",
                "| league | season | hitter level: ref -> scored (factor) | pitcher level: ref -> scored (factor) |",
                "|---|---|---|---|"]
        for lg, label, year, _ in HORIZONS:
            lev = league_levels(lg)
            ref = int(json.loads((ss.ASOF / lg / "config" / "state.json").read_text())["year"]) - 1
            out.append(f"| {label} | {year} | {lev[('H', ref)]:.3f} -> {lev[('H', year)]:.3f} "
                       f"({season_factor(lev, ref, year, 'H'):.3f}) | {lev[('P', ref)]:.3f} -> {lev[('P', year)]:.3f} "
                       f"({season_factor(lev, ref, year, 'SP'):.3f}) |")
        out.append("")
    cache: dict[str, Any] = {}
    for lg, label, year, k in HORIZONS:
        if lg not in cache:
            ss.NEW = runs[0]
            L = ss.League(lg)
            evs = []
            for r in runs:
                ss.NEW = r
                evs.append({int(x["player_id"]): x for x in store.evaluation_records(ss.eng_db("new", lg))})
            cache[lg] = (L, evs, [_year1(r, lg) for r in runs])
        L, evs, y1 = cache[lg]
        scaled = L.cfg["scaled"]
        lev = league_levels(lg) if season_level else {}
        ref = int(json.loads((ss.ASOF / lg / "config" / "state.json").read_text())["year"]) - 1
        rows: list[dict[str, Any]] = []
        for pid, e in evs[0].items():
            if e["level"] != "MLB" or e["age"] is None or any(pid not in ev or ev[pid]["level"] != "MLB" for ev in evs):
                continue
            if any(len(y.get(pid, [])) <= k for y in y1):
                continue
            role = L.role(pid)
            if role == "H":
                ln = L.o_lines["bat"].get(pid, {}).get(year)
                if not ln or ln["pa"] < ss.MIN_PA[scaled]:
                    continue
                act = ln["war"] * (ss.FULL_PA / ln["pa"]) if scaled else ln["war"]
            else:
                ln = L.o_lines["pit"].get(pid, {}).get(year)
                if not ln or ln["ip"] < ss.MIN_IP[scaled]:
                    continue
                act = ln["war"] * (ss.FULL_IP[role] / ln["ip"]) if scaled else ln["war"]
            if season_level:
                act *= season_factor(lev, ref, year, role)
            rows.append({"role": role, "age": int(e["age"]), "act": act, "proj": [y[pid][k] for y in y1]})
        for i, a in enumerate(labels):
            d = max((abs(r["proj"][i] - r["proj"][0]) for r in rows if r["role"] != "H"), default=0.0)
            res[(a, lg, year, "pitcher_maxdiff", "")] = (d, d, 0)
        out += [f"### {label} {year} (path index {k})", "", "| role | band | n | bias: " + " / ".join(labels) + " | R^2: "
                + " / ".join(labels) + " |", "|---|---|---|---|---|"]
        for role in ROLES:
            for lab, lo, hi in BANDS:
                rr = [r for r in rows if r["role"] == role and lo <= r["age"] <= hi]
                n = len(rr)
                if cells is not None:
                    cells[(lg, year, role, lab)] = [(r["act"], r["proj"]) for r in rr]
                cells_b, cells_r = [], []
                for i, a in enumerate(labels):
                    if n < 3:
                        res[(a, lg, year, role, lab)] = (float("nan"), float("nan"), n)
                        cells_b.append("-")
                        cells_r.append("-")
                        continue
                    pred = [r["proj"][i] for r in rr]
                    acts = [r["act"] for r in rr]
                    b, r2 = st.mean(x - p for x, p in zip(acts, pred)), ss.r2(pred, acts)
                    res[(a, lg, year, role, lab)] = (r2, b, n)
                    cells_b.append(f"{b:+.2f}")
                    cells_r.append(f"{r2:.3f}")
                out.append(f"| {role} | {lab} | {n}{'' if n >= MIN_READ else ' (not read)'} | " + " / ".join(cells_b) + " | "
                           + " / ".join(cells_r) + " |")
        out.append("")
    return out, res


def rule(res: dict[tuple[Any, ...], tuple[float, float, int]], arm: str, fv_ok: bool) -> list[str]:
    out = [f"### Rule for {arm} against H", ""]
    a_ok, b_bad, c_bad, e_lines = True, [], [], []
    for lg, year in RULE_H:
        for role in ("H", "SP"):
            for lab in ("27-29", "30-32"):
                h, n = res[("H", lg, year, role, lab)], res[(arm, lg, year, role, lab)]
                if h[2] < MIN_READ:
                    out.append(f"- (a) {lg} {year} {role} {lab}: n {h[2]}, not read"
                               + ("" if h[1] != h[1] else f" (|bias| {abs(h[1]):.2f} -> {abs(n[1]):.2f})"))
                    continue
                ok = abs(n[1]) < abs(h[1])
                a_ok = a_ok and ok
                out.append(f"- (a) {lg} {year} {role} {lab}: |bias| {abs(h[1]):.2f} -> {abs(n[1]):.2f} {'shrinks' if ok else 'DOES NOT shrink'}")
    for key in [k for k in res if k[0] == "H" and k[1] in ("vmlb", "ppl") and k[3] in ROLES]:
        _, lg, year, role, lab = key
        h, n = res[key], res[(arm, lg, year, role, lab)]
        if h[2] < MIN_READ or h[0] != h[0]:
            continue
        if n[0] < h[0] - 0.02:
            b_bad.append(f"{lg} {year} {role} {lab} {h[0]:.3f} -> {n[0]:.3f}")
        if h[1] * n[1] < 0 and abs(n[1]) > abs(h[1]):
            c_bad.append(f"{lg} {year} {role} {lab} {h[1]:+.2f} -> {n[1]:+.2f}")
    e_ok = True
    for lg, year in (("vmlb", 2034), ("ppl", 1953), ("ppl", 1954), ("ppl", 1955)):
        h, n = res[("H", lg, year, "H", "all")], res[(arm, lg, year, "H", "all")]
        ok = abs(n[1]) < abs(h[1])
        e_ok = e_ok and ok
        e_lines.append(f"{lg} {year} {h[1]:+.2f} -> {n[1]:+.2f}{'' if ok else ' (away)'}")
    out += ["", f"- (b) R^2 worse by more than .02: {', '.join(b_bad) if b_bad else 'none'}",
            f"- (c) bias crossing zero by more than its magnitude: {', '.join(c_bad) if c_bad else 'none'}",
            f"- (d) FV unchanged: {'yes' if fv_ok else 'NO'}",
            f"- (e) all-ages hitter bias toward 0: {'; '.join(e_lines)}", "",
            f"**Rule for {arm}: {'PASS' if a_ok and not b_bad and not c_bad and fv_ok and e_ok else 'FAIL'}** "
            f"((a) {'pass' if a_ok else 'fail'}, (b) {'pass' if not b_bad else 'fail'}, (c) {'pass' if not c_bad else 'fail'}, "
            f"(d) {'pass' if fv_ok else 'fail'}, (e) {'pass' if e_ok else 'fail'}).", ""]
    return out


def golden_pitchers_identical(tags: list[str], arm_idx: int) -> tuple[bool, str]:
    """Every pitcher's stored evaluation record and value path identical between H (tags[0]) and the arm (STATUS 3qq (f))."""
    diffs, n = 0, 0
    first = ""
    for lg, _ in ag.LEAGUES:
        ch, ca = ag._ro(ag.BASE / tags[0] / lg / "league.db"), ag._ro(ag.BASE / tags[arm_idx] / lg / "league.db")
        rh = {int(r["player_id"]): r for r in store.evaluation_records(ch)}
        ra = {int(r["player_id"]): r for r in store.evaluation_records(ca)}
        for p, r in rh.items():
            if r["bucket"] not in ("SP", "RP"):
                continue
            n += 1
            o = ra.get(p)
            same = o is not None and all(r[k] == o[k] for k in r.keys() if k != "eval_date")
            if same:
                ph, pa = store.get_path(ch, p), store.get_path(ca, p)
                same = [(y.season, y.war, y.salary, y.value, y.surplus, y.war_rate) for y in ph] == \
                    [(y.season, y.war, y.salary, y.value, y.surplus, y.war_rate) for y in pa]
            if not same:
                diffs += 1
                if not first:
                    first = f"{lg} {p}"
    return diffs == 0, f"{diffs} of {n} pitchers differ" + (f" (first: {first})" if first else "")


def r2_diff_ci(rows: list[tuple[float, list[float]]], i: int, seed: int, n_boot: int = 1000) -> tuple[float, float, float]:
    """R^2(arm i) - R^2(H) and its 90% CI, paired bootstrap over players."""
    def d(rr: list[tuple[float, list[float]]]) -> float:
        acts = [a for a, _ in rr]
        return ss.r2([p[i] for _, p in rr], acts) - ss.r2([p[0] for _, p in rr], acts)
    rng = random.Random(seed)
    n = len(rows)
    bs = sorted(d([rows[int(rng.random() * n)] for _ in range(n)]) for _ in range(n_boot))
    return d(rows), bs[int(.05 * n_boot)], bs[int(.95 * n_boot) - 1]


def rule_qq(res: dict[tuple[Any, ...], tuple[float, float, int]], arm: str, fv_ok: bool, pit: tuple[bool, str],
            cells: dict[tuple[Any, ...], list[tuple[float, list[float]]]] | None = None, arm_i: int = 1,
            title: str = "STATUS 3qq") -> list[str]:
    """STATUS 3qq rule: hitters for (a), (b) and (e); every role for (c); (f) pitchers byte-identical. With ``cells``
    (STATUS 3uu), every failing cell is listed with its n and the 90% CI of its R^2 difference against H."""
    out = [f"### Rule ({title}) for {arm} against H", ""]
    a_ok, b_bad, c_bad, e_lines = True, [], [], []
    fails: list[tuple[str, tuple[Any, ...]]] = []
    for lg, year in RULE_H:
        for lab in ("27-29", "30-32"):
            h, n = res[("H", lg, year, "H", lab)], res[(arm, lg, year, "H", lab)]
            if h[2] < MIN_READ:
                out.append(f"- (a) {lg} {year} H {lab}: n {h[2]}, not read"
                           + ("" if h[1] != h[1] else f" (|bias| {abs(h[1]):.2f} -> {abs(n[1]):.2f})"))
                continue
            ok = abs(n[1]) < abs(h[1])
            a_ok = a_ok and ok
            if not ok:
                fails.append(("a", (lg, year, "H", lab)))
            out.append(f"- (a) {lg} {year} H {lab}: |bias| {abs(h[1]):.2f} -> {abs(n[1]):.2f} {'shrinks' if ok else 'DOES NOT shrink'}")
    for key in [k for k in res if k[0] == "H" and k[1] in ("vmlb", "ppl") and k[3] in ROLES]:
        _, lg, year, role, lab = key
        h, n = res[key], res[(arm, lg, year, role, lab)]
        if h[2] < MIN_READ or h[0] != h[0]:
            continue
        if role == "H" and n[0] < h[0] - 0.02:
            b_bad.append(f"{lg} {year} {lab} {h[0]:.3f} -> {n[0]:.3f}")
            fails.append(("b", (lg, year, role, lab)))
        if h[1] * n[1] < 0 and abs(n[1]) > abs(h[1]):
            c_bad.append(f"{lg} {year} {role} {lab} {h[1]:+.2f} -> {n[1]:+.2f}")
            fails.append(("c", (lg, year, role, lab)))
    e_ok = True
    for lg, year in (("vmlb", 2034), ("ppl", 1953)):
        h, n = res[("H", lg, year, "H", "all")], res[(arm, lg, year, "H", "all")]
        ok = abs(n[1]) < abs(h[1])
        e_ok = e_ok and ok
        if not ok:
            fails.append(("e", (lg, year, "H", "all")))
        e_lines.append(f"{lg} {year} {h[1]:+.2f} -> {n[1]:+.2f}{'' if ok else ' (away)'}")
    held = max(res[(arm, lg, y, "pitcher_maxdiff", "")][0] for lg, _, y, _ in HORIZONS)
    f_ok = pit[0] and held == 0.0
    out += ["", f"- (b) hitter R^2 worse by more than .02: {', '.join(b_bad) if b_bad else 'none'}",
            f"- (c) bias crossing zero by more than its magnitude: {', '.join(c_bad) if c_bad else 'none'}",
            f"- (d) FV unchanged: {'yes' if fv_ok else 'NO'}",
            f"- (e) all-ages hitter bias toward 0 (vMLB 2034, PPL 1953): {'; '.join(e_lines)}",
            f"- (f) pitchers byte-identical: golden {pit[1]}; held-out pitcher projections max |difference| {held:.6f}", "",
            f"**Rule for {arm}: {'PASS' if a_ok and not b_bad and not c_bad and fv_ok and e_ok and f_ok else 'FAIL'}** "
            f"((a) {'pass' if a_ok else 'fail'}, (b) {'pass' if not b_bad else 'fail'}, (c) {'pass' if not c_bad else 'fail'}, "
            f"(d) {'pass' if fv_ok else 'fail'}, (e) {'pass' if e_ok else 'fail'}, (f) {'pass' if f_ok else 'fail'}).", ""]
    if cells is not None:
        out += [f"Failing cells for {arm} (90% CI of R^2 {arm} - R^2 H, paired bootstrap over players, 1000 draws):", "",
                "| condition | cell | n | bias H -> arm | R^2 H -> arm | R^2 difference [90%] | CI includes -.02 |",
                "|---|---|---|---|---|---|---|"]
        for cond, key in fails:
            rows = cells[key]
            h, n = res[("H",) + key], res[(arm,) + key]
            d, lo, hi = r2_diff_ci(rows, arm_i, zlib.crc32(f"{arm}{key}".encode()))
            out.append(f"| ({cond}) | {' '.join(str(x) for x in key)} | {len(rows)} | {h[1]:+.2f} -> {n[1]:+.2f} | "
                       f"{h[0]:.3f} -> {n[0]:.3f} | {d:+.3f} [{lo:+.3f}, {hi:+.3f}] | {'yes' if lo <= -0.02 <= hi else 'no'} |")
        if not fails:
            out.append("| - | none | | | | | |")
        out.append("")
    return out


def v5(tags: list[str], labels: list[str]) -> list[str]:
    out = ["## V-5: hitter : pitcher prospect surplus at equal FV (org prospects, stat confidence < 0.5; mean $M H / P (ratio))", "",
           "| league | arm | FV 45 | FV 50 | FV 55 |", "|---|---|---|---|---|"]
    for lg, label in ag.LEAGUES:
        for t, a in zip(tags, labels):
            c = ag._ro(ag.BASE / t / lg / "league.db")
            pr = [e for e in store.evaluation_records(c) if e["level"] in ORG and e["fv"] is not None
                  and e["stat_confidence"] is not None and float(e["stat_confidence"]) < 0.5]
            cells = []
            for fv in (45, 50, 55):
                h = [float(e["surplus"] or 0) for e in pr if e["fv"] == fv and e["bucket"] not in ("SP", "RP")]
                p = [float(e["surplus"] or 0) for e in pr if e["fv"] == fv and e["bucket"] in ("SP", "RP")]
                if len(h) >= 5 and len(p) >= 5 and st.mean(p) > 0:
                    cells.append(f"{st.mean(h) / 1e6:.1f} / {st.mean(p) / 1e6:.1f} ({st.mean(h) / st.mean(p):.2f})")
                else:
                    cells.append(f"n {len(h)} / {len(p)}")
            out.append(f"| {label} | {a} | " + " | ".join(cells) + " |")
    out.append("")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--asof", nargs="+", required=True)
    ap.add_argument("--golden", nargs=3, required=True)
    ap.add_argument("--labels", nargs="+", default=["H", "R", "RA"])
    ap.add_argument("--rule", choices=("pp", "qq", "uu"), default="pp")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    g, fv_ok = ag.golden(dict(zip(ag.ARMS, a.golden)))
    cells: dict[tuple[Any, ...], list[tuple[float, list[float]]]] = {}
    h, res = heldout(a.asof, a.labels, season_level=a.rule == "uu", cells=cells)
    if a.rule == "uu":
        rules: list[str] = ["## Pre-declared rule (STATUS 3qq conditions (a)-(f), season-level scoring of STATUS 3uu)", ""]
        for i, arm in enumerate(a.labels[1:], start=1):
            rules += rule_qq(res, arm, fv_ok, golden_pitchers_identical(a.golden, min(i, 2)), cells=cells, arm_i=i,
                             title="STATUS 3qq, season-level scoring")
    elif a.rule == "qq":
        rules = ["## Pre-declared rule (STATUS 3qq)", ""]
        for i, arm in enumerate(a.labels[1:], start=1):
            rules += rule_qq(res, arm, fv_ok, golden_pitchers_identical(a.golden, min(i, 2)))
    else:
        rules = ["## Pre-declared rule (STATUS 3pp)", ""]
        for arm in a.labels[1:]:
            rules += rule(res, arm, fv_ok)
    g_head = [f"## Golden effects (columns: H = {a.golden[0]}, C = {a.golden[1]}, A = {a.golden[2]})", ""]
    txt = ["# Item 1 + additive aging: " + ", ".join(f"{l} = {r}" for l, r in zip(a.labels, a.asof)), ""] + rules + h \
        + v5(a.golden, ["H", "C", "A"]) + g_head + g
    a.out.write_text("\n".join(txt) + "\n")
    print(a.out, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
