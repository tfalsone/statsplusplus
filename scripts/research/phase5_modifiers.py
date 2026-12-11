#!/usr/bin/env python3
"""The four deferred development-modifier items (report only; finalization STATUS 5b).

Run from a clean ``git archive`` root with ``PYTHONPATH=<root>/src`` (this script does not put the worktree's ``src`` on the
path). Frozen data: the evaluated golden copy ``--golden`` (``mode=ro``; ratings history and stats are the frozen leagues').

Observations. ``development_rates.collect`` (the D3 measurement: engine-switch cycles and unobservable gaps excluded,
scouting-noise-corrected growth, released players carried as stalled), cycles whose end month is within one month of the start
month, ages 17-26, a positive gap. Hitters on the bat unit (tool -> wOBA fit), pitchers on mean stuff / movement / control.
Outcomes per observation: growth = grow / gap / years, revision = cut / gap / years (shares of the start gap per year).

Covariates at the cycle start d0 ("before" season = the last season whose games end before d0: year(d0) when d0 is in
September or later, else year(d0) - 1):
* gap band: hitters the composite gap (ceiling_score - composite_score in ratings_history at d0; the production tercile edges 6 /
  16), pitchers the mean-tool gap's pooled vMLB + PPL terciles; age band 17-19 / 20-22 / 23-24 / 25-26 (the production bands).
* D8 (hitters): level-relative MiLB performance = the player's OPS minus the PA-weighted OPS of every line in the same MiLB league
  and season, at his most-PA MiLB league of the before season (>= 150 PA); resid = that minus its least-squares fit on the current bat
  unit within the league-season (performance the ratings do not already explain), faded by stat confidence PA / (PA + 300).
* Acc (L / A / H / VH) and work ethic (L / N / H): the copy's current ``latest_ratings`` (no history of either is stored: a proxy,
  as in ``dev_coverage``). Intelligence is reported beside work ethic.
* prior playing time: before-season PA (hitters) / IP (pitchers) summed over every level, MLB included.
* injury proneness (pitchers): ``ratings_history.prone`` at d0 (categories; PPL stores none) (the only stored, dated injury field; ``players`` holds only the
  current injury state).
* age-for-level: the age-typical age of the before season's most-PA / most-IP MiLB level (``LEVEL_NORM_AGE``) minus the age.
* qualifying line (Item 3): a MiLB line of >= 150 PA in the before season.

Held-out test (the pre-declared standard). Base model = per-cell quantiles (P10 / P50 / P90) of the outcome, cell = age band x gap
band (and the age-only cell for the "alone" comparison); modifier model = the same cells split by the covariate's band (numeric
covariates: terciles of the fitting league's values; categories as they are). A modifier cell with fewer than 40 players in the fitting
league falls back to the base cell. Fit on one primary league, score the other with the pinball loss averaged over P10 / P50 / P90,
both directions. The top 1 % of growth shares per age is dropped from the fitting rows only (the production trim).

Effect. Stratified difference of the gap-weighted mean outcome (top band minus bottom band; for categories each level minus the
reference level), within base cells, weighted by the cell's players; 90 % CI by player bootstrap (200 draws). Agreement = the two
leagues' CIs overlap. Monotone = the middle band lies between the outer bands in both leagues. Pass = held-out loss lower in BOTH
directions, CIs overlap, and (numeric) monotone. eMLB has no usable year-apart cycle and is not tested.

Item 3 (report only): gap-weighted realized mean growth of hitters with and without a qualifying MiLB line, by age band, against the
mean of the rows a held-out league draws (``service.hitter_row_rates(leave_out=..., own=False)`` with the yearly mean floor).

    PYTHONPATH=<root>/src python3 scripts/research/phase5_modifiers.py --golden golden-final --out F
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import statistics as st
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"))
AGE_BANDS = ((17, 19), (20, 22), (23, 24), (25, 26))
QS = (0.1, 0.5, 0.9)
MIN_CELL = 40
N_BOOT = 200
MIN_PA = 150
FADE_K = 300.0
PRONE = {"Wrecked": "Fragile", "Fragile": "Fragile", "Normal": "Normal", "Durable": "Durable", "Iron Man": "Durable"}


def month_ok(d0: str, d1: str) -> bool:
    a, b = date.fromisoformat(d0), date.fromisoformat(d1)
    return abs((b.year * 12 + b.month) - (a.year * 12 + a.month) - 12) <= 1


def season_before(d0: str) -> int:
    return int(d0[:4]) if int(d0[5:7]) >= 9 else int(d0[:4]) - 1


def age_band(a: int) -> Optional[str]:
    return next((f"{lo}-{hi}" for lo, hi in AGE_BANDS if lo <= a <= hi), None)


class League:
    def __init__(self, golden: str, lg: str) -> None:
        from statsplusplus.config.evaluation_context import load_evaluation_context
        from statsplusplus.data import development_rates as dr
        from statsplusplus.data.pitcher_perf_data import levels_of
        self.lg = lg
        self.dir = BASE / golden / lg
        self.ctx = load_evaluation_context(self.dir)
        self.conn = sqlite3.connect(f"file:{self.dir / 'league.db'}?mode=ro", uri=True)
        self.scale = self.ctx.ratings_scale
        self.fit = (self.ctx.run_space or {}).get("tool_woba_fit")
        self.pairs = dr.league_switch_pairs(self.conn, scale=self.scale, woba_fit=self.fit)
        self.levels = levels_of(json.loads((self.dir / "config" / "league_settings.json").read_text()))
        self.cur = {int(r[0]): {"acc": r[1] or "?", "we": r[2] or "?", "int": r[3] or "?"} for r in self.conn.execute(
            "SELECT player_id, acc, wrk_ethic, int_ FROM latest_ratings")}

    def gaps_at(self, d: str) -> dict[int, tuple[Optional[float], Optional[float]]]:
        return {int(p): (None if cs is None or cl is None else float(cl) - float(cs), pr) for p, cs, cl, pr in self.conn.execute(
            "SELECT player_id, composite_score, ceiling_score, prone FROM ratings_history WHERE snapshot_date=?", (d,))}

    def bat_lines(self, season: int) -> tuple[dict[int, list[dict[str, Any]]], dict[int, float]]:
        """MiLB batting lines per player (per MiLB league) with OPS, and PA over every level."""
        lines: dict[int, list[dict[str, Any]]] = defaultdict(list)
        tot: dict[int, float] = defaultdict(float)
        for pid, lid, pa, ab, h, d2, t3, hr, bb, hbp, sf in self.conn.execute(
                """SELECT player_id, league_id, SUM(pa), SUM(ab), SUM(h), SUM(d), SUM(t), SUM(hr), SUM(bb), SUM(COALESCE(hbp,0)),
                          SUM(COALESCE(sf,0)) FROM batting_stats WHERE split_id=1 AND year=? GROUP BY 1, 2""", (season,)):
            pa = float(pa or 0)
            tot[int(pid)] += pa
            if lid is None or not pa or not ab:
                continue
            obp_d = (ab or 0) + (bb or 0) + (hbp or 0) + (sf or 0)
            obp = ((h or 0) + (bb or 0) + (hbp or 0)) / obp_d if obp_d else 0.0
            slg = ((h or 0) + (d2 or 0) + 2 * (t3 or 0) + 3 * (hr or 0)) / ab
            lines[int(pid)].append({"lid": int(lid), "pa": pa, "ops": obp + slg, "lv": self.levels.get(int(lid))})
        return lines, tot

    def pit_lines(self, season: int) -> tuple[dict[int, list[dict[str, Any]]], dict[int, float]]:
        lines: dict[int, list[dict[str, Any]]] = defaultdict(list)
        tot: dict[int, float] = defaultdict(float)
        for pid, lid, outs in self.conn.execute(
                "SELECT player_id, league_id, SUM(outs) FROM pitching_stats WHERE split_id=1 AND year=? GROUP BY 1, 2", (season,)):
            ip = float(outs or 0) / 3
            tot[int(pid)] += ip
            if lid is not None and ip:
                lines[int(pid)].append({"lid": int(lid), "ip": ip, "lv": self.levels.get(int(lid))})
        return lines, tot


def _norm_age(lv: Any) -> Optional[int]:
    from statsplusplus.utils.positions import LEVEL_KEY_MAP, LEVEL_NORM_AGE
    key = LEVEL_KEY_MAP.get(lv) if lv is not None else None
    return LEVEL_NORM_AGE.get(key) if key else None


def _ls(x: Sequence[float], y: Sequence[float]) -> tuple[float, float]:
    mx, my = st.fmean(x), st.fmean(y)
    vx = sum((a - mx) ** 2 for a in x)
    b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / vx if vx else 0.0
    return my - b * mx, b


def observations(L: League, hitter: bool) -> list[dict[str, Any]]:
    from statsplusplus.data import development_rates as dr
    from statsplusplus.models.development import MeasureSpec
    kind = dr.HITTER if hitter else dr.PITCHER
    c = dr.collect(L.conn, kind, scale=L.scale, woba_fit=L.fit if hitter else None, spec=MeasureSpec(), switch_pairs=L.pairs)
    keep = {i for i, cy in enumerate(c.cycles) if month_ok(*cy)}
    gcache: dict[str, Any] = {}
    lcache: dict[int, Any] = {}
    rows: list[dict[str, Any]] = []
    for x in c.obs:
        if x.cycle not in keep or x.gap <= 0 or not 17 <= x.age <= 26 or x.years <= 0:
            continue
        d0 = c.cycles[x.cycle][0]
        if d0 not in gcache:
            gcache[d0] = L.gaps_at(d0)
        s = season_before(d0)
        if s not in lcache:
            lcache[s] = L.bat_lines(s) if hitter else L.pit_lines(s)
        lines, tot = lcache[s]
        cg, prone = gcache[d0].get(x.pid, (None, None))
        if hitter and cg is None:
            continue
        cur = L.cur.get(x.pid, {})
        r: dict[str, Any] = {"pid": x.pid, "age": x.age, "ab": age_band(x.age), "g_raw": x.gap if not hitter else max(0.0, cg or 0.0),
                             "w": x.gap, "growth": x.grow / x.gap / x.years, "revision": x.cut / x.gap / x.years,
                             "acc": cur.get("acc", "?"), "we": cur.get("we", "?"), "we_low": (None if cur.get("we", "?") == "?" else int(cur.get("we") == "L")), "int": cur.get("int", "?"),
                             "pt": tot.get(x.pid, 0.0), "prone": PRONE.get(prone) if prone else None, "season": s,
                             "cur_unit": None}
        ls = lines.get(x.pid) or []
        wkey = "pa" if hitter else "ip"
        best = max(ls, key=lambda q: q[wkey]) if ls else None
        na = _norm_age(best["lv"]) if best else None
        r["afl"] = None if na is None else float(na - x.age)
        r["qual"] = 1.0 if hitter and best is not None and best["pa"] >= MIN_PA else 0.0
        if hitter and best is not None and best["pa"] >= MIN_PA:
            r["ops"], r["lid"], r["milb_pa"] = best["ops"], best["lid"], best["pa"]
        rows.append(r)
    if hitter:
        # league environment per MiLB league-season and the ratings' prediction of performance (current bat unit)
        env: dict[tuple[int, int], list[float]] = defaultdict(lambda: [0.0, 0.0])
        for s, (lines, _) in lcache.items():
            for ls in lines.values():
                for q in ls:
                    env[(s, q["lid"])][0] += q["ops"] * q["pa"]
                    env[(s, q["lid"])][1] += q["pa"]
        hist_cur = _bat_unit_at(L, {c.cycles[i][0] for i in keep})
        for r in rows:
            if "ops" in r:
                e = env[(r["season"], r["lid"])]
                r["perf"] = r["ops"] - e[0] / e[1]
        by_s: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            if "perf" in r:
                r["cur_unit"] = hist_cur.get((r["pid"], r["season"]))
                if r["cur_unit"] is not None:
                    by_s[r["season"]].append(r)
        for s, rs in by_s.items():
            a, b = _ls([q["cur_unit"] for q in rs], [q["perf"] for q in rs])
            for q in rs:
                q["d8"] = (q["perf"] - (a + b * q["cur_unit"])) * q["milb_pa"] / (q["milb_pa"] + FADE_K)
    return rows


def _bat_unit_at(L: League, dates: set[str]) -> dict[tuple[int, int], float]:
    """(pid, before season) -> the current bat unit at the cycle start (tool -> wOBA fit), for the D8 rating control."""
    from statsplusplus.config.ratings import norm_continuous
    out: dict[tuple[int, int], float] = {}
    fit = L.fit
    if not fit:
        return out
    for d in dates:
        s = season_before(d)
        for r in L.conn.execute("SELECT player_id, cntct, gap, pow, eye FROM ratings_history WHERE snapshot_date=?", (d,)):
            v = [norm_continuous(x, L.scale) for x in r[1:]]
            if any(q is None for q in v):
                continue
            out[(int(r[0]), s)] = float(fit[0] + sum(a * float(b) for a, b in zip(fit[1:], v)))  # type: ignore[arg-type]
    return out


# ---------------------------------------------------------------------------
# held-out test
# ---------------------------------------------------------------------------

def _q(v: list[float]) -> list[float]:
    s = sorted(v)
    return [s[min(len(s) - 1, int(q * len(s)))] for q in QS]


def _pin(y: float, p: Sequence[float]) -> float:
    return sum(max(q * (y - x), (q - 1) * (y - x)) for q, x in zip(QS, p)) / len(QS)


def _trim(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by[r["age"]].append(r)
    out = []
    for rs in by.values():
        rs = sorted(rs, key=lambda q: q["growth"])
        k = int(len(rs) * 0.01)
        out += rs[: len(rs) - k] if k else rs
    return out


def _cells(rows: Sequence[dict[str, Any]], key: Callable[[dict[str, Any]], Any], oc: str) -> dict[Any, list[float]]:
    by: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by[key(r)].append(r)
    return {k: _q([r[oc] for r in v]) for k, v in by.items() if len({r["pid"] for r in v}) >= MIN_CELL}


def heldout(train: list[dict[str, Any]], test: list[dict[str, Any]], base: Callable[[dict[str, Any]], Any],
            band: Callable[[dict[str, Any]], Any], oc: str) -> tuple[float, float, int]:
    tr = _trim(train)
    cb = _cells(tr, base, oc)
    cm = _cells(tr, lambda r: (base(r), band(r)), oc)
    lb = lm = 0.0
    n = 0
    for r in test:
        pb = cb.get(base(r))
        if pb is None:
            continue
        pm = cm.get((base(r), band(r)), pb)
        lb += _pin(r[oc], pb)
        lm += _pin(r[oc], pm)
        n += 1
    return (lb / n if n else float("nan")), (lm / n if n else float("nan")), n


def strat_diff(rows: Sequence[dict[str, Any]], base: Callable[[dict[str, Any]], Any], band: Callable[[dict[str, Any]], Any],
               hi: Any, lo: Any, oc: str) -> Optional[float]:
    by: dict[Any, dict[Any, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))
    for r in rows:
        c = by[base(r)][band(r)]
        c[0] += r[oc] * r["w"]
        c[1] += r["w"]
        c[2] += 1
    tot = w = 0.0
    for cell in by.values():
        if hi in cell and lo in cell and cell[hi][1] > 0 and cell[lo][1] > 0:
            n = min(cell[hi][2], cell[lo][2])
            tot += n * (cell[hi][0] / cell[hi][1] - cell[lo][0] / cell[lo][1])
            w += n
    return tot / w if w else None


def boot_diff(rows: list[dict[str, Any]], base: Any, band: Any, hi: Any, lo: Any, oc: str, seed: int) -> tuple[Optional[float], float, float]:
    p = strat_diff(rows, base, band, hi, lo, oc)
    by: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by[r["pid"]].append(r)
    pids = list(by)
    rng = random.Random(seed)
    bs = []
    for _ in range(N_BOOT):
        v = strat_diff([q for _ in pids for q in by[pids[int(rng.random() * len(pids))]]], base, band, hi, lo, oc)
        if v is not None:
            bs.append(v)
    bs.sort()
    if not bs:
        return p, float("nan"), float("nan")
    return p, bs[int(.05 * len(bs))], bs[int(.95 * len(bs)) - 1]


def tercile_band(train: Sequence[dict[str, Any]], key: str) -> Callable[[dict[str, Any]], Any]:
    v = sorted(r[key] for r in train if r.get(key) is not None)
    e1, e2 = v[len(v) // 3], v[2 * len(v) // 3]
    return lambda r: None if r.get(key) is None else (0 if r[key] < e1 else 1 if r[key] < e2 else 2)


def _f(v: Optional[float], d: int = 3) -> str:
    return "-" if v is None or v != v else f"{v:+.{d}f}"


def zero_band(train: Sequence[dict[str, Any]], key: str) -> Callable[[dict[str, Any]], Any]:
    """Playing time: 0 = none, 1 = up to the fitting league's median of the positive values, 2 = above it."""
    v = sorted(r[key] for r in train if (r.get(key) or 0) > 0)
    m = v[len(v) // 2] if v else 0.0
    return lambda r: None if r.get(key) is None else (0 if r[key] <= 0 else 1 if r[key] <= m else 2)


def test_covariate(data: dict[str, list[dict[str, Any]]], key: str, label: str, cats: Optional[tuple[Any, Any, list[Any]]],
                   out: list[str], verdicts: list[str], typ: str, order: Optional[list[Any]] = None,
                   zero_split: bool = False) -> None:
    """cats: (reference, None, levels) for categorical covariates; None for numeric (terciles of the fitting league, or
    none / low / high for ``zero_split``). ``order``: the levels in the order baseball implies for the mean (checked in both
    leagues). The pass is for the whole covariate model: held-out loss lower in both directions, every comparison's CIs
    overlap, ordering where one is implied."""
    out += [f"### {typ}: {label}", "",
            "| coordinate | comparison | vMLB effect [90 %] | PPL effect [90 %] | CIs overlap | monotone | held-out vMLB->PPL base / +mod | "
            "PPL->vMLB base / +mod | pass |", "|---|---|---|---|---|---|---|---|---|"]
    gb: Callable[[dict[str, Any]], Any] = lambda r: (r["ab"], r["gb"])  # noqa: E731
    ab: Callable[[dict[str, Any]], Any] = lambda r: r["ab"]  # noqa: E731
    for oc in ("growth", "revision"):
        sub = {lg: [r for r in rs if r.get(key) is not None and r.get(key) != "?"] for lg, rs in data.items()}
        if any(len(v) < 200 for v in sub.values()):
            out.append(f"| {oc} | - | n {len(sub['vmlb'])} | n {len(sub['ppl'])} | - | - | - | - | n too small |")
            continue
        if cats is None:
            bands = {lg: (zero_band(sub[lg], key) if zero_split else tercile_band(sub[lg], key)) for lg in sub}
            comps = [("top vs bottom band", 2, 0)]
        else:
            bands = {lg: (lambda r, key=key: r[key]) for lg in sub}
            comps = [(f"{lv} vs {cats[0]}", lv, cats[0]) for lv in cats[2] if lv != cats[0]]
        ho = [heldout(sub[a_], sub[b_], gb, bands[a_], oc) for a_, b_ in (("vmlb", "ppl"), ("ppl", "vmlb"))]
        better = all(m < b for b, m, _ in ho)
        # ordering (where baseball implies one): numeric = the middle band between the outer bands; categorical with
        # ``order`` = the levels' point effects in that order in both leagues
        if cats is None:
            ok = True
            for lg in sub:
                lo_ = strat_diff(sub[lg], gb, bands[lg], 1, 0, oc)
                hi_ = strat_diff(sub[lg], gb, bands[lg], 2, 1, oc)
                if lo_ is None or hi_ is None or (lo_ > 0) != (hi_ > 0):
                    ok = False
            mono = "yes" if ok else "no"
        elif order:
            ok = True
            for lg in sub:
                pts = [0.0 if lv == cats[0] else strat_diff(sub[lg], gb, bands[lg], lv, cats[0], oc) for lv in order]
                if any(p is None for p in pts) or any(b < a for a, b in zip(pts, pts[1:])):   # type: ignore[operator]
                    ok = False
            mono = "yes" if ok else "no"
        else:
            mono = "-"
        all_ov = True
        for cname, hi, lo in comps:
            eff = {lg: boot_diff(sub[lg], gb, bands[lg], hi, lo, oc, seed=hash((lg, key, oc, cname)) & 0xffff) for lg in sub}
            ov = all(e[0] is not None for e in eff.values()) and not (
                eff["vmlb"][2] < eff["ppl"][1] or eff["ppl"][2] < eff["vmlb"][1])
            all_ov = all_ov and ov
            out.append(f"| {oc} | {cname} | {_f(eff['vmlb'][0])} [{_f(eff['vmlb'][1])}, {_f(eff['vmlb'][2])}] | "
                       f"{_f(eff['ppl'][0])} [{_f(eff['ppl'][1])}, {_f(eff['ppl'][2])}] | {'yes' if ov else 'no'} | {mono} | "
                       f"{ho[0][0]:.4f} / {ho[0][1]:.4f} | {ho[1][0]:.4f} / {ho[1][1]:.4f} | (model below) |")
        passed = better and all_ov and mono in ("yes", "-")
        out.append(f"| {oc} | **model: age x gap band x covariate vs age x gap band** | - | - | {'yes' if all_ov else 'no'} | {mono} | "
                   f"{ho[0][0]:.4f} / {ho[0][1]:.4f} | {ho[1][0]:.4f} / {ho[1][1]:.4f} | {'**PASS**' if passed else 'fail'} |")
        if passed:
            verdicts.append(f"{typ} {label} {oc}")
        # alone: covariate on age only, vs age only
        ho = [heldout(sub[a_], sub[b_], ab, bands[a_] if cats is None else bands[a_], oc) for a_, b_ in (("vmlb", "ppl"), ("ppl", "vmlb"))]
        out.append(f"| {oc} | alone (age band x covariate vs age band) | - | - | - | - | {ho[0][0]:.4f} / {ho[0][1]:.4f} | "
                   f"{ho[1][0]:.4f} / {ho[1][1]:.4f} | {'better both ways' if all(m < b for b, m, _ in ho) else 'not both ways'} |")
    out.append("")


def acc_spread(data: dict[str, list[dict[str, Any]]], typ: str) -> list[str]:
    out = [f"### {typ}: growth and revision spread (P90 - P10 within age band x gap band, player-weighted) by Acc", "",
           "| league | coordinate | L | A | H | VH | n L / A / H / VH |", "|---|---|---|---|---|---|---|"]
    for lg, rs in data.items():
        for oc in ("growth", "revision"):
            cells: dict[Any, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
            for r in rs:
                cells[(r["ab"], r["gb"])][r["acc"]].append(r[oc])
            vals = {}
            for a in ("L", "A", "H", "VH"):
                tot = w = 0.0
                for c in cells.values():
                    v = sorted(c.get(a, []))
                    if len(v) >= 20:
                        tot += len(v) * (v[int(.9 * len(v))] - v[int(.1 * len(v))])
                        w += len(v)
                vals[a] = tot / w if w else None
            ns = [sum(1 for r in rs if r["acc"] == a) for a in ("L", "A", "H", "VH")]
            out.append(f"| {lg} | {oc} | " + " | ".join("-" if vals[a] is None else f"{vals[a]:.3f}" for a in ("L", "A", "H", "VH"))
                       + f" | {' / '.join(map(str, ns))} |")
    return out + [""]


def acc_fv(data: dict[str, list[dict[str, Any]]], typ: str) -> list[str]:
    """What the measured Acc=L growth difference implies in FV points: diff (share / yr) x the years to 27 x the mean composite gap."""
    out = [f"### {typ}: the measured Acc = L effect in FV points (rough)", "",
           "Implied points = stratified growth difference (L minus A, share of the gap per year) x mean years left to 27 x mean composite "
           "gap of the Acc = L players (hitters: the composite gap; pitchers: the mean-tool gap in rating points). Against the flat -5.", "",
           "| league | growth diff L - A | years to 27 | mean gap | implied FV points | flat penalty |", "|---|---|---|---|---|---|"]
    gb = lambda r: (r["ab"], r["gb"])  # noqa: E731
    for lg, rs in data.items():
        d = strat_diff(rs, gb, lambda r: r["acc"], "L", "A", "growth")
        ls = [r for r in rs if r["acc"] == "L"]
        if d is None or not ls:
            continue
        yrs = st.fmean(max(0, 27 - r["age"]) for r in ls)
        gap = st.fmean(r["g_raw"] for r in ls)
        out.append(f"| {lg} | {d:+.3f} | {yrs:.1f} | {gap:.1f} | {d * yrs * gap:+.1f} | -5 |")
    return out + [""]


def item3(Ls: dict[str, League], data: dict[str, list[dict[str, Any]]]) -> list[str]:
    from statsplusplus.evaluation import development as dev
    from statsplusplus.evaluation.pitcher_dist import mean_floor_rows, rows_by_age_of
    from statsplusplus.evaluation.service import hitter_row_rates
    out = ["## Item 3: hitter selection growth (report only)", "",
           "Gap-weighted mean growth share per year (sum grow / years over sum gap is the same as the weighted mean of the shares). "
           "Rows = the mean of the rows a held-out league draws (leave-one-out prior, yearly mean floor). Qualifying = a MiLB line of "
           f">= {MIN_PA} PA in the before season. Difference = qualifying minus rows, 90 % CI by player bootstrap.", "",
           "| league | age band | qualifying: n / realized | not qualifying: n / realized | rows | qualifying - rows [90 %] | qualifying - not, within gap band [90 %] |",
           "|---|---|---|---|---|---|---|"]
    names = {"vmlb": "vMLB", "ppl": "PPL"}
    for lg, rs in data.items():
        rates = hitter_row_rates(Ls[lg].ctx, leave_out=names[lg], own=False)
        raw = rows_by_age_of(rates)
        ages = dev.development_ages(Ls[lg].ctx.development_rates, "hitter")
        rows, _ = mean_floor_rows(raw, {a: r.growth for a, r in ages.items()}, {a: r.revision for a, r in ages.items()})
        rmean = {a: st.fmean(r[0] for r in v) for a, v in rows.items() if v}
        for lo, hi in AGE_BANDS + ((17, 26),):
            sel = [r for r in rs if lo <= r["age"] <= hi]
            q = [r for r in sel if r["qual"]]
            nq = [r for r in sel if not r["qual"]]
            if len(q) < 30:
                continue

            def wm(v: Sequence[dict[str, Any]]) -> float:
                return sum(r["growth"] * r["w"] for r in v) / sum(r["w"] for r in v)

            def rows_mean(v: Sequence[dict[str, Any]]) -> float:
                return sum(rmean.get(min(26, max(17, r["age"])), 0.0) * r["w"] for r in v) / sum(r["w"] for r in v)
            by: dict[int, list[dict[str, Any]]] = defaultdict(list)
            for r in q:
                by[r["pid"]].append(r)
            pids = list(by)
            rng = random.Random(hash((lg, lo)) & 0xffff)
            bs = []
            for _ in range(N_BOOT):
                s = [x for _ in pids for x in by[pids[int(rng.random() * len(pids))]]]
                bs.append(wm(s) - rows_mean(s))
            bs.sort()
            dq = boot_diff(sel, lambda r: r["gb"], lambda r: r["qual"], 1.0, 0.0, "growth", seed=hash((lg, lo, "q")) & 0xffff)
            out.append(f"| {lg} | {lo}-{hi} | {len(q)} / {wm(q):+.3f} | {len(nq)} / {(wm(nq) if nq else float('nan')):+.3f} | "
                       f"{rows_mean(q):+.3f} | {wm(q) - rows_mean(q):+.3f} [{bs[int(.05 * N_BOOT)]:+.3f}, {bs[int(.95 * N_BOOT) - 1]:+.3f}] | "
                       f"{_f(dq[0])} [{_f(dq[1])}, {_f(dq[2])}] |")
    return out + [""]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", default="golden-final")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import statsplusplus
    out = [f"# Deferred development modifiers (report only; STATUS 5b; code `{Path(statsplusplus.__file__).resolve().parent.parent.parent}`, "
           f"data `{a.golden}`)", "", "Definitions and the pre-declared standard in the header of `phase5_modifiers.py`. Effects are "
           "shares of the start gap per year.", ""]
    Ls = {lg: League(a.golden, lg) for lg, _ in LEAGUES}
    data: dict[str, dict[str, list[dict[str, Any]]]] = {"hitters": {}, "pitchers": {}}
    for typ, hit in (("hitters", True), ("pitchers", False)):
        for lg in Ls:
            data[typ][lg] = observations(Ls[lg], hit)
    # gap bands: hitters production edges; pitchers pooled terciles of the mean-tool gap
    pg = sorted(r["g_raw"] for lg in data["pitchers"] for r in data["pitchers"][lg])
    pe = (pg[len(pg) // 3], pg[2 * len(pg) // 3])
    for typ, edges in (("hitters", (6.0, 16.0)), ("pitchers", pe)):
        for rs in data[typ].values():
            for r in rs:
                r["gb"] = sum(1 for e in edges if r["g_raw"] >= e)
    out += ["## Sample", "", "| type | league | observations | players | with D8 residual | qualifying line | with age-for-level |",
            "|---|---|---|---|---|---|---|"]
    for typ in data:
        for lg, rs in data[typ].items():
            out.append(f"| {typ} | {lg} | {len(rs)} | {len({r['pid'] for r in rs})} | {sum(1 for r in rs if r.get('d8') is not None)} | "
                       f"{sum(1 for r in rs if r['qual'])} | {sum(1 for r in rs if r.get('afl') is not None)} |")
    out += [f"", f"Pitcher gap tercile edges (mean-tool gap, rating points): {pe[0]:.1f} / {pe[1]:.1f}.", ""]
    verdicts: list[str] = []
    out += ["## Item 1: hitter performance modifier (D8)", ""]
    test_covariate(data["hitters"], "d8", "D8 residual (level-relative OPS beyond the ratings, faded)", None, out, verdicts, "hitters")
    for typ in data:
        for rs in data[typ].values():
            for r in rs:
                if r.get("d8") is not None:
                    r["d8_sign"] = 1 if r["d8"] > 0 else 0
    out += ["One-sidedness: tercile steps of the D8 residual within age x gap band (middle minus bottom, top minus middle):", ""]
    for oc in ("growth", "revision"):
        for lg, rs in data["hitters"].items():
            sub = [r for r in rs if r.get("d8") is not None]
            bd = tercile_band(sub, "d8")
            gb = lambda r: (r["ab"], r["gb"])  # noqa: E731
            lo_ = strat_diff(sub, gb, bd, 1, 0, oc)
            hi_ = strat_diff(sub, gb, bd, 2, 1, oc)
            out.append(f"- {lg} {oc}: middle - bottom {_f(lo_)}, top - middle {_f(hi_)}")
    out += ["", "Split by sign (positive residual vs negative, raw means):", ""]
    for oc in ("growth", "revision"):
        for lg, rs in data["hitters"].items():
            sub = [r for r in rs if r.get("d8") is not None]
            pos = [r for r in sub if r["d8"] > 0]
            neg = [r for r in sub if r["d8"] <= 0]
            mp = sum(r[oc] * r["w"] for r in pos) / sum(r["w"] for r in pos) if pos else float("nan")
            mn = sum(r[oc] * r["w"] for r in neg) / sum(r["w"] for r in neg) if neg else float("nan")
            out.append(f"- {lg} {oc}: positive residual n {len(pos)} mean {mp:+.3f}; negative n {len(neg)} mean {mn:+.3f}")
    out.append("")
    out += ["## Item 2: accuracy as a measured modifier", ""]
    for typ in data:
        test_covariate(data[typ], "acc", "Acc (current, proxy)", ("A", None, ["L", "H", "VH"]), out, verdicts, typ)
        out += acc_spread(data[typ], typ) + acc_fv(data[typ], typ)
    out += item3(Ls, data["hitters"])
    out += ["## Item 4: R-I2 diagnostics", ""]
    for typ in data:
        test_covariate(data[typ], "we", "work ethic (current, proxy)", ("N", None, ["L", "H"]), out, verdicts, typ, order=["L", "N", "H"])
        test_covariate(data[typ], "we_low", "work ethic L vs not L (post-hoc variant, information only)", (0, None, [1]), out, [], typ)
        test_covariate(data[typ], "int", "intelligence (current, proxy; reference)", ("N", None, ["L", "H"]), out, verdicts, typ, order=["L", "N", "H"])
        test_covariate(data[typ], "pt", "prior-season playing time (PA / IP, all levels; none / up to the median / above)", None, out, verdicts, typ, zero_split=True)
        test_covariate(data[typ], "afl", "age-for-level (level's typical age - age)", None, out, verdicts, typ)
    test_covariate(data["pitchers"], "prone", "injury proneness at the cycle start (ratings_history.prone; Wrecked with Fragile, Iron Man with Durable)", ("Normal", None, ["Fragile", "Durable"]), out, verdicts, "pitchers")
    out += ["## Passing readings", ""] + ([f"- {v}" for v in verdicts] or ["- none"]) + [""]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(out) + "\n")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
