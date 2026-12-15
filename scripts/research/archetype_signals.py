#!/usr/bin/env python3
"""Advancement and elite-tool signals for development (report only; finalization STATUS 3rr Step 1).

Reads one evaluated golden copy per league (``--gold``, ``mode=ro``): ratings snapshots through
``development_rates._History`` (the D3 loader and its engine-switch exclusions), through the persistence study's ``L``
wrapper (unblended hitter ceiling). Nothing is written to a league database.

Observations: one-year windows (11-13 months apart by calendar month, as D3), neither excluded by the measurement,
prospects 17-22 with a positive gap (potential - current, unit of the type) at the window start. Per observation:
  growth  = (current_end - current_start) / gap / years
  revision = (potential_end - potential_start) / gap / years     (negative = a cut)
Signals at the window start:
  advancement  percentile of the player's current tool score (hitters: the bat unit of the tool -> wOBA fit; pitchers:
               mean stuff / movement / control; both unblended, tools only) among ALL players of the same age in the
               league at that snapshot; bands < 50, 50-75, 75-90, 90+.
  elite tool   max single-tool POTENTIAL >= 70 on the 20-80 scale (hitters: contact / gap / power / eye; pitchers: stuff /
               movement / control; defence and speed have no stored potential), compared inside a fixed ceiling band
               (hitters: unblended ceiling; pitchers: stored ceiling score).
Level-for-age is not measured here (the history holds no level per snapshot).

Hold-out: per-cell P10 / P50 / P90 of growth and of revision fitted on one league, scored on the other (pinball loss, both
directions). Cells under ``MIN_CELL`` fall back to the age-band row. Baselines: age band only (the current engines) and
gap band within age (the 3hh arm). A signal holds when it beats the age-only baseline in both directions.

    python3 scripts/research/archetype_signals.py --gold golden-hp5 --out data/baselines/archetypes/step1.md
"""
from __future__ import annotations

import argparse
import math
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev_coverage as dc  # noqa: E402
import persistence_study as ps  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402

MIN_CELL = 40
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
AGEB = (("17-19", 17, 19), ("20-22", 20, 22))
ADV = (("< 50", 0, 50), ("50-75", 50, 75), ("75-90", 75, 90), ("90+", 90, 101))
CEIL = (("< 55", None, 55), ("55-59", 55, 60), ("60-64", 60, 65), ("65+", 65, None))
QS = (0.1, 0.5, 0.9)
POT_H = ("pot_cntct", "pot_gap", "pot_pow", "pot_eye")
POT_P = ("pot_stf", "pot_mov", "pot_ctrl")


def _band(v: Optional[float], bands: Sequence[tuple[str, Optional[float], Optional[float]]]) -> Optional[str]:
    if v is None:
        return None
    for lab, lo, hi in bands:
        if (lo is None or v >= lo) and (hi is None or v < hi):
            return lab
    return None


def _ageband(a: int) -> Optional[str]:
    for lab, lo, hi in AGEB:
        if lo <= a <= hi:
            return lab
    return None


def _pct_by_age(h: Any, d: str) -> dict[int, float]:
    """Percentile (0-100) of each player's current tool score among same-age players at snapshot d."""
    by: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for p, x in h.snaps[d].items():
        a = ps._age(h.dob.get(p), d)
        if a is not None:
            by[a].append((x.c, p))
    out: dict[int, float] = {}
    for rows in by.values():
        rows.sort()
        n = len(rows)
        for i, (_, p) in enumerate(rows):
            out[p] = 100.0 * (i + 0.5) / n
    return out


def _max_pot(lg: Any, k: str, d: str) -> dict[int, float]:
    cols = POT_H if k == "H" else POT_P
    out: dict[int, float] = {}
    for r in lg.conn.execute(f"SELECT player_id, {', '.join(cols)} FROM ratings_history WHERE snapshot_date=?", (d,)):
        v = [norm_continuous(x, lg.scale) for x in r[1:]]
        if any(x is None for x in v):
            continue
        out[int(r[0])] = max(float(x) for x in v if x is not None)
    return out


def observations(lg: Any, k: str) -> list[dict[str, Any]]:
    h = lg.h[k]
    rows: list[dict[str, Any]] = []
    for a in h.dates:
        for b in h.dates:
            if b <= a or not dc._month_ok(a, b):
                continue
            if not lg.ok(a, b, k):
                continue
            yrs = ps._days(a, b) / 365.25
            adv = _pct_by_age(h, a)
            mp = _max_pot(lg, k, a)
            ceil = lg.unblended(a) if k == "H" else lg.stored_ceiling(a)
            comp = lg.composite_at(a) if k == "H" else {}
            sa, sb = h.snaps[a], h.snaps[b]
            for p, x in sa.items():
                if p not in sb:
                    continue
                age = ps._age(h.dob.get(p), a)
                if age is None or not 17 <= age <= 22:
                    continue
                g0 = x.p - x.c
                if g0 <= 0:
                    continue
                c = ceil.get(p)
                if k == "H" and c is not None and comp.get(p) is not None:
                    c = max(c, float(comp[p]))
                rows.append({"pid": p, "age": age, "ab": _ageband(age), "g0": g0, "adv": adv.get(p),
                             "advb": _band(adv.get(p), ADV), "cb": _band(c, CEIL),
                             "elite": None if p not in mp else mp[p] >= 70.0,
                             "grow": (sb[p].c - x.c) / g0 / yrs, "rev": (sb[p].p - x.p) / g0 / yrs})
    # one-year windows overlap across start dates; keep every window (clustered by player in the CIs)
    return rows


def _mean_ci(rows: Sequence[dict[str, Any]], key: str) -> tuple[float, float, float, int]:
    if not rows:
        return float("nan"), float("nan"), float("nan"), 0
    per: dict[int, list[float]] = defaultdict(list)
    for r in rows:
        per[r["pid"]].append(r[key])
    pm = [st.fmean(v) for v in per.values()]
    m = st.fmean(pm)
    se = st.stdev(pm) / math.sqrt(len(pm)) if len(pm) > 2 else float("nan")
    return m, m - 1.645 * se, m + 1.645 * se, len(pm)


def _fmt(t: tuple[float, float, float, int]) -> str:
    m, lo, hi, n = t
    return f"n {n}" if m != m or lo != lo else f"{m:+.2f} [{lo:+.2f}, {hi:+.2f}] n {n}"


def _quant(v: Sequence[float], q: float) -> float:
    s = sorted(v)
    i = q * (len(s) - 1)
    lo = int(math.floor(i))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def _pin(y: float, preds: Sequence[float]) -> float:
    return sum(max(q * (y - p), (q - 1) * (y - p)) for q, p in zip(QS, preds)) / len(QS)


def _gapband(rows: Sequence[dict[str, Any]], edges: dict[str, tuple[float, float]], r: dict[str, Any]) -> str:
    lo, hi = edges[r["ab"]]
    return "lo" if r["g0"] < lo else ("hi" if r["g0"] >= hi else "mid")


def _fit(train: Sequence[dict[str, Any]], keyf: Any, key: str) -> dict[Any, list[float]]:
    cells: dict[Any, list[float]] = defaultdict(list)
    for r in train:
        cells[keyf(r)].append(r[key])
    return {c: [_quant(v, q) for q in QS] for c, v in cells.items() if len(v) >= MIN_CELL}


def _score(train: Sequence[dict[str, Any]], test: Sequence[dict[str, Any]], keyf: Any, key: str) -> tuple[float, int]:
    fit = _fit(train, keyf, key)
    base = _fit(train, lambda r: r["ab"], key)
    tot, n, fb = 0.0, 0, 0
    for r in test:
        pr = fit.get(keyf(r))
        if pr is None:
            pr = base.get(r["ab"])
            fb += 1
        if pr is None:
            continue
        tot += _pin(r[key], pr)
        n += 1
    return (tot / n if n else float("nan")), fb


def _edges(rows: Sequence[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    out = {}
    for lab, _, _ in AGEB:
        g = [r["g0"] for r in rows if r["ab"] == lab]
        if len(g) >= 30:
            out[lab] = (_quant(g, 1 / 3), _quant(g, 2 / 3))
    return out


def report(gold: str) -> list[str]:
    out = ["# Archetype signals: advancement and elite tools (report only)", "",
           f"Golden copy `{gold}`; definitions in the header of `archetype_signals.py`. Observations are one-year windows of "
           f"prospects 17-22 with a positive gap (D3 exclusions). Cells: mean share [90% CI by player] n players. Growth = "
           f"share of the gap closed in the current score per year; revision = change in potential per year as a share of "
           f"the gap (negative = cut). eMLB is a reference column and is not read.", ""]
    for k, kname in (("H", "hitters"), ("P", "pitchers")):
        data: dict[str, list[dict[str, Any]]] = {}
        for code, label in LEAGUES:
            lg = ps.L(gold, code)
            data[code] = observations(lg, k)
            lg.conn.close()
        out += [f"## {kname}", ""]
        for code, label in LEAGUES:
            rs = data[code]
            out += [f"### {label}: {len(rs)} windows, {len({r['pid'] for r in rs})} players", ""]
            out += ["| age | advancement | growth | revision | mean gap |", "|---|---|---|---|---|"]
            for lab, _, _ in AGEB:
                for al, _, _ in ADV:
                    c = [r for r in rs if r["ab"] == lab and r["advb"] == al]
                    out.append(f"| {lab} | {al} | {_fmt(_mean_ci(c, 'grow'))} | {_fmt(_mean_ci(c, 'rev'))} | "
                               f"{(st.fmean(r['g0'] for r in c) if c else float('nan')):.1f} |")
            out += ["", "| ceiling band | elite tool (max potential >= 70) | growth | revision |", "|---|---|---|---|"]
            for cl, _, _ in CEIL:
                for e in (True, False):
                    c = [r for r in rs if r["cb"] == cl and r["elite"] is e]
                    out.append(f"| {cl} | {'yes' if e else 'no'} | {_fmt(_mean_ci(c, 'grow'))} | {_fmt(_mean_ci(c, 'rev'))} |")
            out.append("")
        out += [f"### Hold-out ({kname}; pinball loss at P10 / P50 / P90, lower is better; fit league -> scored league)", "",
                "| model | key | fit -> score | growth loss | revision loss | cells fallen back (growth) |",
                "|---|---|---|---|---|---|"]
        models: list[tuple[str, str, Any]] = [
            ("age only (HEAD)", "age band", lambda r: r["ab"]),
            ("advancement", "age x advancement", lambda r: (r["ab"], r["advb"])),
            ("elite tool in ceiling band", "age x ceiling x elite", lambda r: (r["ab"], r["cb"], r["elite"])),
            ("advancement + elite", "age x adv x elite", lambda r: (r["ab"], r["advb"], r["elite"])),
        ]
        for pair in (("vmlb", "ppl"), ("ppl", "vmlb")):
            tr, te = data[pair[0]], data[pair[1]]
            ed = _edges(tr)
            gk = lambda r, ed=ed: (r["ab"], _gapband(tr, ed, r)) if r["ab"] in ed else (r["ab"], "mid")  # noqa: E731
            mm = models[:1] + [("gap band (3hh arm)", "age x gap tercile", gk)] + models[1:] + [
                ("gap + advancement", "age x gap x advancement", lambda r, gk=gk: (gk(r), r["advb"]))]
            for name, kd, f in mm:
                lg_, fb = _score(tr, te, f, "grow")
                lr_, _ = _score(tr, te, f, "rev")
                out.append(f"| {name} | {kd} | {pair[0]} -> {pair[1]} | {lg_:.4f} | {lr_:.4f} | {fb} |")
        out.append("")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default="golden-hp5")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    lines = report(a.gold)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(lines) + "\n")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
