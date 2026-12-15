#!/usr/bin/env python3
"""The stat weight measured within each league across seasons, and the PPL regulars' mechanism check (report only;
finalization STATUS 3tt Steps 1-2).

Inputs, read only: the as-of engine runs of ``scorecard_build.py`` (``--arm``, default agR = item 1), their copies' own
as-of league DB (ratings Acc, MLB batting before the as-of date) and the later frozen copies (scored seasons), through
``prior_pa_diag.rows_for`` (scorecard_score season lines, roles) and ``evaluation_store``. As-of caveat (STATUS §3a).

Season pairs (one ratings snapshot each; a pair = the as-of ratings + MLB stats before it -> one scored season):
vMLB as-of 2033-09-16 -> 2034 (path index 1); PPL as-of 1953-04-10 -> 1953 / 1954 / 1955 (path index 0 / 1 / 2);
eMLB 2034 reference (own column, not read). Rows: hitters MLB-level at the as-of date with >= 130 PA in the scored season.

Step 1. Regulars (prior-season PA >= 450, prior PA as in ``prior_pa_diag``): residual per 600 PA (realized - projected rate)
and season bias (actual - projected WAR), by the ratings' scouting accuracy (Acc) and by tercile of the prior-season line:
OPS+ (100 x (OBP / lg OBP + SLG / lg SLG - 1), league MLB totals of that season, no park factor) and stat - tool WAR (the
record's lead over the ratings, what a larger stat weight would move toward). 90% bootstrap CIs of the mean.

Step 2. The stat weight is the cap c of ``player_value.stat_war_weight`` (the ramp kept; c = 0.30 now). A row's projection
at cap c = the stored path WAR x ((1 - sw(c)) tool_war + sw(c) stat_war) / peak_war (sw from the career PA / IP of the as-of
copy, as the engine computes it); the share of rows whose stored peak reproduces at c = 0.30 is reported. Fit: c on a 0..1
grid (step .05) minimising the mean squared WAR error over all scored hitters; 90% bootstrap CI. Shrunk weight (D1):
w x c_own + (1 - w) x c_pooled, w = S / (S + 2), S = scored seasons in the fit, c_pooled fitted on the fit rows of both
primary leagues. Hold-out: PPL every ordered season pair (fit on one, score on another); vMLB (one season) 5-fold over
players, 20 repeats, the pooled prior from the training folds + all PPL seasons. Rule: adopted for PPL only if the shrunk
weight improves held-out loss against c = 0.30 in every directed pair; for vMLB only if it does not worsen the
cross-validated loss.

    python3 scripts/research/stat_weight_within.py --arm agR --out F [--json F2]
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import prior_pa_diag as ppd  # noqa: E402
import scorecard_score as ss  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.evaluation.player_value import stat_war_weight  # noqa: E402
from statsplusplus.evaluation.constants import STAT_WAR_WEIGHT_CAP  # noqa: E402

PAIRS = (("vmlb", 2034, 1), ("ppl", 1953, 0), ("ppl", 1954, 1), ("ppl", 1955, 2), ("emlb", 2034, 1))
LABEL = {"vmlb": "vMLB", "ppl": "PPL", "emlb": "eMLB (ref)"}
GRID = [i / 20 for i in range(21)]
REG = 450
N_BOOT = 300
ACC = ("VH", "H", "A", "L")
Row = dict[str, Any]


def _as_of_extras(run: str, lg: str) -> tuple[dict[int, Any], dict[int, tuple[int, float]], dict[int, float]]:
    """Acc, career (PA, IP) before the as-of date, and the last as-of season's OPS+ per player."""
    c = sqlite3.connect(f"file:{ss.SC / run / 'root' / 'data' / lg / 'league.db'}?mode=ro", uri=True)
    acc = {int(p): a for p, a in c.execute("SELECT player_id, acc FROM latest_ratings")}
    pa = {int(p): int(v or 0) for p, v in c.execute(
        "SELECT player_id, SUM(ab + COALESCE(bb,0) + COALESCE(hbp,0) + COALESCE(sf,0)) FROM mlb_batting_stats "
        "WHERE split_id=1 GROUP BY 1")}
    ip = {int(p): float(v or 0) for p, v in c.execute(
        "SELECT player_id, SUM(ip) FROM mlb_pitching_stats WHERE split_id=1 GROUP BY 1")}
    car = {p: (pa.get(p, 0), ip.get(p, 0.0)) for p in set(pa) | set(ip)}
    last = c.execute("SELECT MAX(year) FROM mlb_batting_stats WHERE split_id=1").fetchone()[0]
    q = ("SUM(h), SUM(ab), SUM(bb), SUM(COALESCE(hbp,0)), SUM(COALESCE(sf,0)), "
         "SUM(h + d + 2 * t + 3 * hr)")
    lg_h, lg_ab, lg_bb, lg_hbp, lg_sf, lg_tb = c.execute(
        f"SELECT {q} FROM mlb_batting_stats WHERE split_id=1 AND year=?", (last,)).fetchone()
    lg_obp = (lg_h + lg_bb + lg_hbp) / (lg_ab + lg_bb + lg_hbp + lg_sf)
    lg_slg = lg_tb / lg_ab
    ops: dict[int, float] = {}
    for p, h, ab, bb, hbp, sf, tb in c.execute(
            f"SELECT player_id, {q} FROM mlb_batting_stats WHERE split_id=1 AND year=? GROUP BY 1", (last,)):
        den = (ab or 0) + (bb or 0) + (hbp or 0) + (sf or 0)
        if den > 0 and ab:
            ops[int(p)] = 100.0 * (((h + bb + hbp) / den) / lg_obp + (tb / ab) / lg_slg - 1.0)
    c.close()
    return acc, car, ops


def load(run: str) -> dict[tuple[str, int], list[Row]]:
    extras = {lg: _as_of_extras(run, lg) for lg in {p[0] for p in PAIRS}}
    data: dict[tuple[str, int], list[Row]] = {}
    for lg, year, k in PAIRS:
        acc, car, ops = extras[lg]
        rows = ppd.rows_for(run, lg, year, k)
        for r in rows:
            r["acc"] = acc.get(r["pid"])
            r["cpa"], r["cip"] = car.get(r["pid"], (0, 0.0))
            r["ops"] = ops.get(r["pid"])
            r["lead"] = None if r["tool"] is None or r["stat"] is None else r["stat"] - r["tool"]
            r["lg"], r["year"] = lg, year
        data[(lg, year)] = rows
    return data


# ---------------------------------------------------------------------------
# statistics
# ---------------------------------------------------------------------------

def mean_ci(xs: Sequence[float], seed: int) -> tuple[float, float, float]:
    m = st.mean(xs)
    rng = random.Random(seed)
    n = len(xs)
    bs = sorted(st.mean(xs[int(rng.random() * n)] for _ in range(n)) for _ in range(N_BOOT))
    return m, bs[int(.05 * N_BOOT)], bs[int(.95 * N_BOOT) - 1]


def usable(r: Row) -> bool:
    return r["tool"] is not None and r["stat"] is not None and r["peak"] > 0.05


def proj_at(r: Row, cap: float) -> float:
    if not usable(r):
        return float(r["proj"])
    sw = stat_war_weight(r["cpa"], r["cip"], cap=cap)
    return float(r["proj"]) * float((1 - sw) * r["tool"] + sw * r["stat"]) / float(r["peak"])


def reproduces(r: Row) -> bool:
    sw = stat_war_weight(r["cpa"], r["cip"])
    return bool(abs((1 - sw) * r["tool"] + sw * r["stat"] - r["peak"]) < 0.01)


def loss(rows: Sequence[Row], cap: Optional[float]) -> float:
    return float(st.mean((r["act"] - (r["proj"] if cap is None else proj_at(r, cap))) ** 2 for r in rows))


def fit(rows: Sequence[Row]) -> float:
    return min(GRID, key=lambda c: (loss(rows, c), abs(c - STAT_WAR_WEIGHT_CAP)))


def fit_ci(rows: list[Row], seed: int) -> tuple[float, float, float]:
    m = fit(rows)
    rng = random.Random(seed)
    n = len(rows)
    bs = sorted(fit([rows[int(rng.random() * n)] for _ in range(n)]) for _ in range(N_BOOT // 3))
    return m, bs[int(.05 * len(bs))], bs[int(.95 * len(bs)) - 1]


def shrink(own: float, pooled: float, s: int) -> float:
    w = s / (s + 2)
    return w * own + (1 - w) * pooled


# ---------------------------------------------------------------------------
# Step 1
# ---------------------------------------------------------------------------

def _cell(rows: list[Row], label: str, seed: int) -> str:
    if len(rows) < 2:
        return f"| {label} | {len(rows)} | - | - |"
    a = mean_ci([r["rrate"] - r["prate"] for r in rows], seed)
    b = mean_ci([r["act"] - r["proj"] for r in rows], seed + 1)
    nr = "" if len(rows) >= ppd.MIN_READ else " (not read)"
    return f"| {label} | {len(rows)}{nr} | {a[0]:+.2f} [{a[1]:+.2f}, {a[2]:+.2f}] | {b[0]:+.2f} [{b[1]:+.2f}, {b[2]:+.2f}] |"


def terciles(rows: list[Row], key: str) -> list[tuple[str, list[Row]]]:
    rr = sorted((r for r in rows if r[key] is not None), key=lambda r: r[key])
    if len(rr) < 3:
        return []
    n = len(rr)
    cuts = [rr[: n // 3], rr[n // 3: 2 * n // 3], rr[2 * n // 3:]]
    return [(f"{nm} ({c[0][key]:.1f} to {c[-1][key]:.1f})", c) for nm, c in zip(("low", "mid", "high"), cuts) if c]


def step1(data: dict[tuple[str, int], list[Row]], run: str) -> list[str]:
    out = [f"## Step 1. Mechanism check under arm {run}", "",
           "### Acc among MLB hitters at the as-of date (all MLB-level hitters evaluated; scored rows; scored regulars)", "",
           "| league | " + " | ".join(ACC) + " | n |", "|---|" + "---|" * (len(ACC) + 1)]
    for lg in ("vmlb", "ppl", "emlb"):
        ss.NEW = run
        conn = ss.eng_db("new", lg)
        hit = {int(r["player_id"]) for r in store.evaluation_records(conn)
               if r["level"] == "MLB" and r["bucket"] not in ("SP", "RP")}
        acc_all = [_as_of_extras(run, lg)[0].get(p) for p in hit]
        year = next(y for g, y, _ in PAIRS if g == lg)
        scored = data[(lg, year)]
        for nm, pool in (("all MLB hitters", acc_all), (f"scored {year}", [r["acc"] for r in scored]),
                         (f"scored {year}, regulars", [r["acc"] for r in scored if r["prior"] >= REG])):
            n = len(pool)
            out.append(f"| {LABEL[lg]}: {nm} | " + " | ".join(f"{100 * pool.count(a) / n:.0f}%" for a in ACC) + f" | {n} |")
    hdr = ["| group | n | per-600 residual [90%] | season bias [90%] |", "|---|---|---|---|"]
    for lg, year, _ in PAIRS:
        reg = [r for r in data[(lg, year)] if r["prior"] >= REG]
        out += ["", f"### {LABEL[lg]} {year}: regulars (prior PA >= {REG})", ""] + hdr
        out.append(_cell(reg, "all regulars", 3))
        for a in ACC:
            out.append(_cell([r for r in reg if r["acc"] == a], f"Acc {a}", 5))
        for key, nm in (("ops", "prior OPS+"), ("lead", "stat - tool WAR")):
            for lab, c in terciles(reg, key):
                out.append(_cell(c, f"{nm} {lab}", 7))
    return out


# ---------------------------------------------------------------------------
# Step 2
# ---------------------------------------------------------------------------

def step2(data: dict[tuple[str, int], list[Row]]) -> tuple[list[str], dict[str, Any]]:
    use = {k: [r for r in v if usable(r)] for k, v in data.items()}
    allr = {k: v for k, v in data.items()}
    ppl_years = [y for g, y, _ in PAIRS if g == "ppl"]
    out = ["## Step 2. Stat weight (the cap c of `stat_war_weight`) within each league", "",
           "Pairs used: vMLB 2033-09-16 -> 2034; PPL 1953-04-10 -> 1953, 1954, 1955 (one ratings snapshot, three scored "
           "seasons; the same players recur, so the PPL pairs are not independent); eMLB 2034 reference. Not built: PPL "
           "season-start pairs from the 1954 / 1955 ratings (no as-of copy at those dates: the as-of copies are rebuilds "
           "and `ratings_history` holds neither Acc nor fielding), vMLB 2035 (no complete season after a later snapshot: "
           "the live 2035-07 copy is mid-season).", "",
           "| pair | scored hitters | with tool and stat WAR | stored peak reproduces at c = 0.30 |", "|---|---|---|---|"]
    for lg, year, _ in PAIRS:
        u = use[(lg, year)]
        out.append(f"| {LABEL[lg]} {year} | {len(allr[(lg, year)])} | {len(u)} | "
                   f"{100 * sum(reproduces(r) for r in u) / max(1, len(u)):.0f}% |")
    # per-pair fits
    out += ["", "### Fitted cap per scored season (all ages; in-sample loss)", "",
            "| pair | c [90%] | loss at 0.30 | loss at c | regulars: loss at 0.30 -> at c |", "|---|---|---|---|---|"]
    fits: dict[tuple[str, int], tuple[float, float, float]] = {}
    for i, (lg, year, _) in enumerate(PAIRS):
        u = use[(lg, year)]
        fits[(lg, year)] = fit_ci(u, 17 + i)
        c = fits[(lg, year)][0]
        reg = [r for r in allr[(lg, year)] if r["prior"] >= REG]
        out.append(f"| {LABEL[lg]} {year} | {c:.2f} [{fits[(lg, year)][1]:.2f}, {fits[(lg, year)][2]:.2f}] | "
                   f"{loss(allr[(lg, year)], STAT_WAR_WEIGHT_CAP):.3f} | {loss(allr[(lg, year)], c):.3f} | "
                   f"{loss(reg, STAT_WAR_WEIGHT_CAP):.3f} -> {loss(reg, c):.3f} |")
    # PPL directed pairs
    vm = use[("vmlb", 2034)]
    out += ["", "### PPL hold-out across seasons (fit on one season, score on another; S = 1 in the fit)", "",
            "| fit -> scored | c own | c pooled (vMLB + fit season) | c shrunk | loss at 0.30 | own | shrunk | shrunk better |",
            "|---|---|---|---|---|---|---|---|"]
    ppl_ok = True
    for a in ppl_years:
        for b in ppl_years:
            if a == b:
                continue
            own = fits[("ppl", a)][0]
            pooled = fit(vm + use[("ppl", a)])
            sh = shrink(own, pooled, 1)
            l0, lo, ls = (loss(allr[("ppl", b)], c) for c in (STAT_WAR_WEIGHT_CAP, own, sh))
            ppl_ok = ppl_ok and ls < l0
            out.append(f"| {a} -> {b} | {own:.2f} | {pooled:.2f} | {sh:.2f} | {l0:.3f} | {lo:.3f} | {ls:.3f} | "
                       f"{'yes' if ls < l0 else 'no'} |")
    # vMLB cross-validation
    ppl_all = [r for y in ppl_years for r in use[("ppl", y)]]
    rng = random.Random(29)
    tot = {"0.30": 0.0, "own": 0.0, "shrunk": 0.0}
    n_scored = 0
    owns: list[float] = []
    for _ in range(20):
        idx = list(range(len(vm)))
        rng.shuffle(idx)
        for f in range(5):
            test = [vm[i] for j, i in enumerate(idx) if j % 5 == f]
            train = [vm[i] for j, i in enumerate(idx) if j % 5 != f]
            own = fit(train)
            sh = shrink(own, fit(train + ppl_all), 1)
            owns.append(own)
            tot["0.30"] += loss(test, STAT_WAR_WEIGHT_CAP) * len(test)
            tot["own"] += loss(test, own) * len(test)
            tot["shrunk"] += loss(test, sh) * len(test)
            n_scored += len(test)
    cv = {k: v / n_scored for k, v in tot.items()}
    vm_ok = cv["shrunk"] <= cv["0.30"]
    out += ["", "### vMLB hold-out (one season: 5-fold over players, 20 repeats; pooled prior = training folds + all PPL seasons)", "",
            "| loss at 0.30 | own (fold fits: median c) | shrunk | shrunk not worse |", "|---|---|---|---|",
            f"| {cv['0.30']:.3f} | {cv['own']:.3f} ({st.median(owns):.2f}) | {cv['shrunk']:.3f} | {'yes' if vm_ok else 'no'} |"]
    # full-data per-league weights
    ppl_own = fit_ci(ppl_all, 31)
    vm_own = fits[("vmlb", 2034)]
    pooled_all = fit(vm + ppl_all)
    cal = {"vmlb": shrink(vm_own[0], pooled_all, 1), "ppl": shrink(ppl_own[0], pooled_all, len(ppl_years))}
    out += ["", "### Per-league weight from all pairs (D1: w = S / (S + 2))", "",
            "| league | S | c own [90%] | c pooled | w | c shrunk |", "|---|---|---|---|---|---|",
            f"| vMLB | 1 | {vm_own[0]:.2f} [{vm_own[1]:.2f}, {vm_own[2]:.2f}] | {pooled_all:.2f} | {1 / 3:.2f} | {cal['vmlb']:.3f} |",
            f"| PPL | {len(ppl_years)} | {ppl_own[0]:.2f} [{ppl_own[1]:.2f}, {ppl_own[2]:.2f}] | {pooled_all:.2f} | "
            f"{len(ppl_years) / (len(ppl_years) + 2):.2f} | {cal['ppl']:.3f} |",
            f"| eMLB (ref) | 1 | {fits[('emlb', 2034)][0]:.2f} [{fits[('emlb', 2034)][1]:.2f}, {fits[('emlb', 2034)][2]:.2f}] | - | - | - |",
            "", f"Rule: PPL shrunk weight better than 0.30 in every directed pair: {'yes' if ppl_ok else 'no'}; vMLB shrunk "
            f"weight not worse than 0.30 cross-validated: {'yes' if vm_ok else 'no'}. "
            f"**{'ADOPTED' if ppl_ok and vm_ok else 'NOT ADOPTED'}** (report only)."]
    res = {"adopted": ppl_ok and vm_ok, "ppl_ok": ppl_ok, "vmlb_ok": vm_ok, "cap": cal,
           "own": {"vmlb": vm_own[0], "ppl": ppl_own[0]}, "pooled": pooled_all, "cv": cv}
    return out, res


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--arm", default="agR")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    data = load(a.arm)
    out = ["# Stat weight within league, PPL regulars' mechanism (report only)", "",
           "Definitions in the header of `stat_weight_within.py`. As-of caveat (STATUS §3a). Cells with n < 15 are reported, "
           "not read.", ""]
    out += step1(data, a.arm) + [""]
    s2, res = step2(data)
    out += s2
    a.out.write_text("\n".join(out) + "\n")
    if a.json:
        a.json.write_text(json.dumps(res, indent=1))
    print(a.out, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
