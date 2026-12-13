#!/usr/bin/env python3
"""Horizon test: do one-year rating changes accumulate (random walk) or average out? (report only; STATUS 3dd Step 2)

For prospects aged 25 or younger at the first snapshot, present in every snapshot of a chain d0 -> d1 -> d2 of two
consecutive, non-overlapping periods: a = change d0 -> d1, b = change d1 -> d2, s = a + b = change d0 -> d2. Reports, per
unit (each tool's current and potential, and the development unit of ``development_rates``: hitters the bat wOBA
of the four tools through the league's tool -> wOBA fit, pitchers the mean of the three tools; the stored composite is not
used because each snapshot's score was written by the model of its day), the variance ratio Var(s) / Var(one period)
(one period = the mean of Var(a) and Var(b)), the autocorrelation corr(a, b), and 90% bootstrap intervals over players
(1,000 resamples). Var(s) = Var(a) + Var(b) + 2 Cov(a, b), so the ratio is 2 (1 + rho) when the two periods have equal
variance: near 2 the changes accumulate, near 1 they cancel (rho near -0.5).

Chains:
  * D3-clean year chains (each period 365 +- 60 days, no engine switch, no snapshot gap over UNOBSERVABLE_GAP_DAYS):
    searched in every league; none exist in the stored history (counts printed).
  * PPL year chain 1953-04-10 -> 1954-03-08 -> 1955-03-07: the first year contains the 280-day snapshot gap, so it is
    OUTSIDE D3. The gap pair's league-wide median shifts (the switch test, which is not applied to gaps this long) and
    the peak-age (27-28) regulars' median change are printed beside it.
  * D3-clean half-year chains (each period 4-8 months): vMLB 2033-10-04 -> 2034-03-17 -> 2034-10-07,
    PPL 1954-11-08 -> 1955-05-02 -> 1955-11-19. The same reading at a half-year horizon.

Units are 20-80 points (``norm_continuous`` of the league's scale); hitters contact / gap / power / eye, pitchers stuff /
the movement tool (HRA where the league rates it) / control. Hitter vs pitcher by role (11 / 12 / 13 = pitcher).

Usage:
    python3 scripts/research/horizon_test.py [--golden golden-pos-I6] [--out /tmp/pp/horizon.md]
"""
from __future__ import annotations

import argparse
import random
import sqlite3
import statistics as st
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = ("vmlb", "ppl", "emlb")
PITCHER_ROLES = (11, 12, 13)
HIT_TOOLS = ("cntct", "gap", "pow", "eye")
PIT_TOOLS = ("stf", "hra", "ctrl")
RELAXED = {"ppl": ("1953-04-10", "1954-03-08", "1955-03-07")}
HALF = {"vmlb": ("2033-10-04", "2034-03-17", "2034-10-07"), "ppl": ("1954-11-08", "1955-05-02", "1955-11-19")}
N_BOOT = 1000
YEAR_DAYS, YEAR_TOL = 365, 60


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _age(dob: str, d: str) -> int:
    b, x = date.fromisoformat(dob), date.fromisoformat(d)
    return x.year - b.year - ((x.month, x.day) < (b.month, b.day))


class League:
    def __init__(self, golden: str, lg: str) -> None:
        d = BASE / golden / lg
        self.ctx = load_evaluation_context(d)
        self.conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
        self.scale = self.ctx.ratings_scale
        fit = (self.ctx.run_space or {}).get("tool_woba_fit")
        self.pairs = dr.league_switch_pairs(self.conn, scale=self.scale, woba_fit=fit)
        self.hist = {"hitters": dr._History(self.conn, dr.HITTER, self.scale, fit, self.pairs),
                     "pitchers": dr._History(self.conn, dr.PITCHER, self.scale, None, self.pairs)}
        self.dates = [r[0] for r in self.conn.execute("SELECT DISTINCT snapshot_date FROM ratings_history ORDER BY 1")]
        roles = ",".join(map(str, PITCHER_ROLES))
        self.kind = {int(p): ("pitchers" if r in PITCHER_ROLES else "hitters") for p, r in
                     self.conn.execute("SELECT player_id, role FROM players")}
        self.dob = {int(p): str(b) for p, b in self.conn.execute(
            "SELECT player_id, date_of_birth FROM players WHERE date_of_birth IS NOT NULL")}
        self._snap: dict[str, dict[int, dict[str, float]]] = {}
        del roles

    def snap(self, d: str) -> dict[int, dict[str, float]]:
        if d not in self._snap:
            cols = [*HIT_TOOLS, *PIT_TOOLS]
            sel = ", ".join([*cols, *(f"pot_{c}" for c in cols)])
            out: dict[int, dict[str, float]] = {}
            for row in self.conn.execute(f"SELECT player_id, {sel} FROM ratings_history WHERE snapshot_date = ?", (d,)):
                v: dict[str, float] = {}
                names = [*cols, *(f"pot_{c}" for c in cols)]
                for name, x in zip(names, row[1:1 + len(names)]):
                    n = norm_continuous(x, self.scale) if x is not None else None
                    if n is not None:
                        v[name] = float(n)
                if row[-2] is not None:
                    v["composite"] = float(row[-2])
                if row[-1] is not None:
                    v["ceiling"] = float(row[-1])
                out[int(row[0])] = v
            self._snap[d] = out
        return self._snap[d]

    def clean(self, d0: str, d1: str) -> Optional[str]:
        for h in self.hist.values():
            why = h.exclusion_reason(d0, d1)
            if why:
                return why
        return None

    def year_chains(self) -> list[tuple[str, str, str]]:
        out = []
        for i, a in enumerate(self.dates):
            for b in self.dates[i + 1:]:
                if abs(_days(a, b) - YEAR_DAYS) > YEAR_TOL or self.clean(a, b):
                    continue
                for c in self.dates:
                    if c > b and abs(_days(b, c) - YEAR_DAYS) <= YEAR_TOL and not self.clean(b, c):
                        out.append((a, b, c))
        return out


def units(kind: str) -> list[str]:
    tools = HIT_TOOLS if kind == "hitters" else PIT_TOOLS
    return [*tools, *(f"pot_{t}" for t in tools), "unit current", "unit potential"]


def _var(v: Sequence[float]) -> float:
    return st.pvariance(v) if len(v) > 1 else float("nan")


def _corr(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) < 3:
        return float("nan")
    ma, mb = st.mean(a), st.mean(b)
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    return sab / (saa * sbb) ** 0.5 if saa > 0 and sbb > 0 else float("nan")


def stats(rows: Sequence[tuple[float, float]]) -> tuple[float, float, float, float]:
    a = [r[0] for r in rows]
    b = [r[1] for r in rows]
    s = [x + y for x, y in rows]
    one = (_var(a) + _var(b)) / 2
    return (_var(s) / one if one > 0 else float("nan")), _corr(a, b), _var(a), _var(b)


def boot(rows: Sequence[tuple[float, float]], seed: int) -> tuple[tuple[float, float], tuple[float, float]]:
    rng = random.Random(seed)
    n = len(rows)
    rs, cs = [], []
    for _ in range(N_BOOT):
        smp = [rows[rng.randrange(n)] for _ in range(n)]
        r, c, _, _ = stats(smp)
        rs.append(r)
        cs.append(c)
    rs.sort()
    cs.sort()
    return (rs[int(.05 * N_BOOT)], rs[int(.95 * N_BOOT) - 1]), (cs[int(.05 * N_BOOT)], cs[int(.95 * N_BOOT) - 1])


def reading(lo: float, hi: float) -> str:
    if lo > 1.3 and hi >= 1.7 and lo <= 2.5:
        return "accumulates"
    if hi < 1.7:
        return "averages out" if lo <= 1.3 else "partial (between)"
    if lo > 1.3:
        return "accumulates"
    return "undetermined"


def chain_table(L: League, chain: tuple[str, str, str], out: list[str], seed: int) -> dict[str, dict[str, Any]]:
    d0, d1, d2 = chain
    s0, s1, s2 = L.snap(d0), L.snap(d1), L.snap(d2)
    res: dict[str, dict[str, Any]] = {}
    for kind in ("hitters", "pitchers"):
        pids = [p for p in s0 if p in s1 and p in s2 and L.kind.get(p) == kind and p in L.dob
                and _age(L.dob[p], d0) <= 25]
        out.append(f"\n{kind}: {len(pids)} prospects (age <= 25 at {d0}) present at all three snapshots.\n")
        out.append("| unit | n | Var(a) | Var(b) | Var(a+b) / Var(one period) [90% CI] | corr(a, b) [90% CI] | reading |")
        out.append("|---|---|---|---|---|---|---|")
        res[kind] = {}
        for k, u in enumerate(units(kind)):
            if u.startswith("unit"):
                h = L.hist[kind].snaps
                g = (lambda r: r.c) if u == "unit current" else (lambda r: r.p)
                rows = [(g(h[d1][p]) - g(h[d0][p]), g(h[d2][p]) - g(h[d1][p])) for p in pids
                        if p in h.get(d0, {}) and p in h.get(d1, {}) and p in h.get(d2, {})]
            else:
                rows = [(s1[p][u] - s0[p][u], s2[p][u] - s1[p][u]) for p in pids if u in s0[p] and u in s1[p] and u in s2[p]]
            if len(rows) < 30:
                continue
            r, c, va, vb = stats(rows)
            (rlo, rhi), (clo, chi) = boot(rows, seed + k)
            read = reading(rlo, rhi)
            res[kind][u] = (r, rlo, rhi, c, read, len(rows))
            out.append(f"| {u} | {len(rows)} | {va:.2f} | {vb:.2f} | {r:.2f} [{rlo:.2f}, {rhi:.2f}] | {c:+.2f} [{clo:+.2f}, {chi:+.2f}] | {read} |")
    return res


def gap_check(L: League, d0: str, d1: str, out: list[str]) -> None:
    out.append(f"\nSwitch check on the gap pair {d0} -> {d1} ({_days(d0, d1)} days; the detector skips pairs this long):\n")
    out.append("| type | league-wide median shift, largest group (raw-point threshold) | peak-age 27-28 regulars: median change current / potential (n) |")
    out.append("|---|---|---|")
    for kind, h in L.hist.items():
        a, b = h.snaps.get(d0, {}), h.snaps.get(d1, {})
        both = [p for p in b if p in a]
        shifts = {}
        for i, g in enumerate(h.kind.groups):
            shifts[f"{g} current"] = st.median(b[p].gc[i] - a[p].gc[i] for p in both)
            shifts[f"{g} potential"] = st.median(b[p].gp[i] - a[p].gp[i] for p in both)
        k, v = max(shifts.items(), key=lambda t: abs(t[1]))
        thr = dr.SWITCH_MIN_RAW_POINTS * dr.raw_point_grade(L.scale)
        pc, pp, npk = h.frame(d0, d1, 27, 28)
        out.append(f"| {kind} | {k} {v:+.2f} ({thr:.2f}) | {pc:+.4f} / {pp:+.4f} ({npk}) |")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--golden", default="golden-pos-I6")
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "pp" / "horizon.md"))
    args = ap.parse_args()
    out = [f"# Horizon test on {args.golden} (report only)", "\nDefinitions in the header of `horizon_test.py`. "
           "Reading: CI of the ratio above 1.3 = accumulates; CI below 1.7 = averages out; otherwise undetermined."]
    summary: list[str] = []
    for i, lg in enumerate(LEAGUES):
        L = League(args.golden, lg)
        out.append(f"\n## {lg}\n")
        yc = L.year_chains()
        out.append(f"D3-clean year chains (two consecutive 365 +- 60 day periods): {len(yc)}"
                   + (": " + "; ".join(" -> ".join(c) for c in yc) if yc else "."))
        for c in yc:
            out.append(f"\n### D3-clean year chain {' -> '.join(c)}")
            r = chain_table(L, c, out, 1000 * i)
            summary += [f"| {lg} | year, D3-clean | {k} | {u} | {v[5]} | {v[0]:.2f} [{v[1]:.2f}, {v[2]:.2f}] | {v[3]:+.2f} | {v[4]} |"
                        for k, d in r.items() for u, v in d.items() if u.startswith("unit")]
        if lg in RELAXED:
            c = RELAXED[lg]
            out.append(f"\n### Year chain {' -> '.join(c)} (first year OUTSIDE D3: {L.clean(c[0], c[1])})")
            for a, b in zip(L.dates, L.dates[1:]):
                if c[0] <= a and b <= c[1] and _days(a, b) > dr.UNOBSERVABLE_GAP_DAYS:
                    gap_check(L, a, b, out)
            r = chain_table(L, c, out, 1000 * i + 100)
            summary += [f"| {lg} | year, first year outside D3 | {k} | {u} | {v[5]} | {v[0]:.2f} [{v[1]:.2f}, {v[2]:.2f}] | {v[3]:+.2f} | {v[4]} |"
                        for k, d in r.items() for u, v in d.items() if u.startswith("unit")]
        if lg in HALF:
            c = HALF[lg]
            why = L.clean(c[0], c[1]) or L.clean(c[1], c[2])
            out.append(f"\n### Half-year chain {' -> '.join(c)} ({'D3-clean' if not why else 'NOT clean: ' + why}; "
                       f"{_days(c[0], c[1])} + {_days(c[1], c[2])} days)")
            r = chain_table(L, c, out, 1000 * i + 200)
            summary += [f"| {lg} | half-year, D3-clean | {k} | {u} | {v[5]} | {v[0]:.2f} [{v[1]:.2f}, {v[2]:.2f}] | {v[3]:+.2f} | {v[4]} |"
                        for k, d in r.items() for u, v in d.items() if u.startswith("unit")]
    out.append("\n## Summary (the development unit: hitters bat wOBA of the four tools, pitchers the mean of the three tools)\n")
    out.append("| league | chain | type | unit | n | ratio [90% CI] | corr(a, b) | reading |")
    out.append("|---|---|---|---|---|---|---|---|")
    out += summary
    Path(args.out).write_text("\n".join(out) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
