#!/usr/bin/env python3
"""Pitcher development by component and by pitch (Phase A, item 3), in the Phase 1-2 framework.

Same cycles and exclusions as ``data.development_rates`` (quiet-period cycles, engine-switch and long-gap cycles
excluded, released players kept as stalled, trimmed top 1% gainers), applied to one rating at a time: current and
potential of stuff, movement, HRA, PBABIP, control, and each pitch. A rate is a share of the rating's own gap per year.
eMLB has no usable cycle (engine switch inside every cycle), so vMLB and PPL are the evidence.

    python3 scripts/research/pitcher_development.py [bands|closure|pitches|perleague|age]
"""
from __future__ import annotations

import sqlite3
import sys
from dataclasses import replace
from typing import Any, Callable, Optional, Sequence

import pitcher_common as pc
from statsplusplus.config.ratings import norm_continuous
from statsplusplus.data import development_rates as dr
from statsplusplus.evaluation import development as dev
from statsplusplus.models.development import DevObs, MeasureSpec, NoiseModel

LEAGUES = ("vmlb", "ppl")
TOOLS = ("stf", "mov", "hra", "pbabip", "ctrl")
PITCHES = ("fst", "snk", "sld", "crv", "chg", "splt", "cutt")
OTHER_PITCHES = ("cir_chg", "scr", "frk", "kncrv", "knbl")
MIN_GAP = 3.0
MIN_POT = 40.0          # a pitch counts when its potential is at least this (junk pitches carry no development signal)
BANDS = ((17, 19), (20, 22), (23, 24), (25, 26))
SPEC = MeasureSpec(min_n=15, trim_top=0.01, closure_last_age=26)
PITCHER_ROLES = (11, 12, 13)


class RawStore:
    """Raw pitcher ratings of every snapshot of one league, loaded once."""

    def __init__(self, league: str, baseline: str = pc.BASELINE) -> None:
        self.league = league
        self.conn = pc.conn_for(league, baseline)
        self.scale = pc.scale_for(league, baseline)
        cols = list(TOOLS) + list(pc.PITCH_COLS)
        q = "SELECT h.snapshot_date, h.player_id, " + ", ".join(f"h.{c}, h.pot_{c}" for c in cols) + \
            " FROM ratings_history h JOIN players p USING(player_id) WHERE p.role IN (11,12,13) AND p.date_of_birth IS NOT NULL"
        self.rows: dict[str, dict[int, sqlite3.Row]] = {}
        self.conn.row_factory = sqlite3.Row
        for r in self.conn.execute(q):
            self.rows.setdefault(str(r["snapshot_date"]), {})[int(r["player_id"])] = r
        self.dob = {int(r[0]): str(r[1]) for r in self.conn.execute(
            "SELECT player_id, date_of_birth FROM players WHERE role IN (11,12,13) AND date_of_birth IS NOT NULL")}
        self.switch_pairs = dr.league_switch_pairs(self.conn, scale=self.scale, woba_fit=None)
        # cycles and exclusions come from the real pitcher history (stuff / movement / control)
        base = dr._History(self.conn, dr.PITCHER, self.scale, None, self.switch_pairs)
        self.dates = base.dates
        cyc = dr.quiet_cycles(self.conn, base.dates)
        self.rule = "quiet_period"
        if not cyc:
            cyc, self.rule = dr.annual_cycles(base.dates), "anniversary_fallback"
        self.excluded = {c: base.exclusion_reason(*c) for c in cyc}
        self.cycles = [c for c in cyc if not self.excluded[c]]
        self.seasons = [dr.cycle_season(self.conn, *c) for c in self.cycles]


Getter = Callable[[sqlite3.Row, str], Optional[tuple[float, float]]]


def tool_getter(col: str) -> Getter:
    def get(r: sqlite3.Row, scale: str) -> Optional[tuple[float, float]]:
        c, p = norm_continuous(r[col], scale), norm_continuous(r["pot_" + col], scale)
        return None if c is None or p is None else (c, p)
    return get


def pitch_getter(cols: Sequence[str]) -> Getter:
    """A pitch (or a group of pitches: the best of them by potential) as a rating pair; 0 = does not have it (20)."""
    def one(r: sqlite3.Row, col: str, scale: str) -> tuple[float, float]:
        return (norm_continuous(r[col], scale) or 20.0, norm_continuous(r["pot_" + col], scale) or 20.0)
    def get(r: sqlite3.Row, scale: str) -> Optional[tuple[float, float]]:
        return max((one(r, c, scale) for c in cols), key=lambda t: t[1])
    return get


def unit_getter(r: sqlite3.Row, scale: str) -> Optional[tuple[float, float]]:
    vals = [tool_getter(c)(r, scale) for c in ("stf", "mov", "ctrl")]
    if any(v is None for v in vals):
        return None
    return (sum(v[0] for v in vals if v) / 3, sum(v[1] for v in vals if v) / 3)


class CompHistory(dr._History):
    """``_History`` over one rating of the pitchers: current / potential of the component as the unit."""

    def __init__(self, store: RawStore, getter: Getter, min_pot: float = 0.0) -> None:
        self.conn, self.scale = store.conn, store.scale
        self.kind = dr._Kind("component", "rating_points", MIN_GAP, (6.0, 10.0), ("x",))
        self.min_pot = min_pot
        self.dob = store.dob
        self.snaps = {}
        for d, rows in store.rows.items():
            for pid, r in rows.items():
                v = getter(r, store.scale)
                if v is not None and pid in store.dob:
                    self.snaps.setdefault(d, {})[pid] = dr._R(v[0], v[1], (v[0],), (v[1],))
        self.dates = sorted(self.snaps)
        self._regular, self._pa, self._frame = {}, {}, {}
        self.switches = self._detect_switches(store.switch_pairs)
        self.switch_pairs = {(s.start, s.end) for s in self.switches}

    def observations(self, d0: str, d1: str, spec: MeasureSpec, noise: NoiseModel, cycle: int) -> list[DevObs]:
        out = super().observations(d0, d1, spec, noise, cycle)
        if self.min_pot:
            s0 = self.snaps[d0]
            out = [x for x in out if s0[x.pid].p >= self.min_pot]
        return out


def component_obs(store: RawStore, getter: Getter, min_pot: float = 0.0) -> tuple[list[DevObs], NoiseModel]:
    hist = CompHistory(store, getter, min_pot)
    noise = hist.noise_model(SPEC)
    obs: list[DevObs] = []
    for i, (d0, d1) in enumerate(store.cycles):
        obs += hist.observations(d0, d1, SPEC, noise, i)
    return obs, noise


def band_rates(obs: Sequence[DevObs], bands: Sequence[tuple[int, int]] = BANDS, n_boot: int = 0) -> dict[tuple[int, int], dict[str, float]]:
    """Trimmed gap-weighted growth and revision per year by age band (observations remapped to the band's first age)."""
    out: dict[tuple[int, int], dict[str, float]] = {}
    for lo, hi in bands:
        sel = [replace(x, age=lo) for x in obs if lo <= x.age <= hi and x.gap > 0]
        spec = MeasureSpec(min_age=lo, max_age=lo, min_n=15, trim_top=0.01)
        r = dev.rates_by_age(sel, spec).get(lo)
        if r is None:
            continue
        row = {"n": r.n_obs, "players": r.n_players, "growth": r.growth, "revision": r.revision, "cut25": r.cut25, "raise25": r.raise25}
        if n_boot:
            b = dev.bootstrap_ranges(sel, spec, n_boot)
            row["g_lo"], row["g_hi"] = b.growth[lo]
            row["r_lo"], row["r_hi"] = b.revision[lo]
        out[(lo, hi)] = row
    return out


def per_age(obs: Sequence[DevObs]) -> dict[int, Any]:
    return dev.rates_by_age(obs, MeasureSpec(min_n=15, trim_top=0.01))


def _f(v: Optional[float], d: int = 2) -> str:
    return "—" if v is None else f"{v:+.{d}f}"


def load_all() -> dict[str, RawStore]:
    return {lg: RawStore(lg) for lg in LEAGUES}


def components() -> dict[str, tuple[Getter, float]]:
    comps: dict[str, tuple[Getter, float]] = {"unit (mean stf/mov/ctrl)": (unit_getter, 0.0)}
    for t in TOOLS:
        comps[t] = (tool_getter(t), 0.0)
    for p in PITCHES:
        comps[p] = (pitch_getter([p]), MIN_POT)
    comps["other pitches (best of 5)"] = (pitch_getter(OTHER_PITCHES), MIN_POT)
    return comps


def pooled(stores: dict[str, RawStore], getter: Getter, min_pot: float) -> tuple[dict[str, list[DevObs]], list[DevObs]]:
    per: dict[str, list[DevObs]] = {}
    allobs: list[DevObs] = []
    off = 0
    for lg, s in stores.items():
        o, _ = component_obs(s, getter, min_pot)
        per[lg] = o
        allobs += [replace(x, cycle=x.cycle + off) for x in o]
        off += len(s.cycles)
    return per, allobs


def table_bands() -> None:
    stores = load_all()
    print("\n## Cycles used")
    for lg, s in stores.items():
        print(f"- {lg}: rule {s.rule}; usable {s.cycles}; seasons {sorted(set(s.seasons))}; excluded "
              + "; ".join(f"{c[0]}->{c[1]} ({w})" for c, w in s.excluded.items() if w))
    print("\n## Growth / potential revision per year as a share of the rating's own gap (pooled vMLB + PPL; bootstrap 5-95% on growth)")
    print("| component | age | n obs (players) | growth (5-95%) | revision (5-95%) | cut >=25% | raise >=25% |")
    print("|---|---|---|---|---|---|---|")
    for name, (g, mp) in components().items():
        _, allobs = pooled(stores, g, mp)
        br = band_rates(allobs, n_boot=60)
        for (lo, hi), r in br.items():
            print(f"| {name} | {lo}-{hi} | {r['n']} ({r['players']}) | {r['growth']:+.3f} ({r['g_lo']:+.3f}, {r['g_hi']:+.3f}) | "
                  f"{r['revision']:+.3f} ({r['r_lo']:+.3f}, {r['r_hi']:+.3f}) | {r['cut25']:.2f} | {r['raise25']:.2f} |")


def table_perleague() -> None:
    stores = load_all()
    print("\n## Per league: growth / revision by band (sign and size stability across leagues)")
    print("| component | age | vMLB growth / rev (n) | PPL growth / rev (n) |")
    print("|---|---|---|---|")
    for name, (g, mp) in components().items():
        per, _ = pooled(stores, g, mp)
        br = {lg: band_rates(o) for lg, o in per.items()}
        for b in BANDS:
            cells = []
            for lg in LEAGUES:
                r = br[lg].get(b)
                cells.append("—" if r is None else f"{r['growth']:+.3f} / {r['revision']:+.3f} ({r['n']})")
            print(f"| {name} | {b[0]}-{b[1]} | {cells[0]} | {cells[1]} |")


def table_closure() -> None:
    stores = load_all()
    print("\n## Effective closure by 27 from each start age (chained per-age rates, cuts counted as lost gap), pooled")
    print("| component | 17 | 19 | 21 | 22 | 23 | 24 | 25 |")
    print("|---|---|---|---|---|---|---|---|")
    for name, (g, mp) in components().items():
        _, allobs = pooled(stores, g, mp)
        rates = per_age(allobs)
        gr, rv = {a: r.growth for a, r in rates.items()}, {a: r.revision for a, r in rates.items()}
        cells = []
        for a in (17, 19, 21, 22, 23, 24, 25):
            cells.append(f"{dev.effective_closure(gr, rv, a, 26, True):.2f}/{dev.effective_closure(gr, rv, a, 26, False):.2f}" if a in gr else "—")
        print(f"| {name} | " + " | ".join(cells) + " |")
    print("\n(cells: with cuts / growth only)")


def table_age() -> None:
    stores = load_all()
    print("\n## Per-age growth and revision, pooled")
    comps = components()
    ages = range(17, 27)
    print("| component | measure | " + " | ".join(str(a) for a in ages) + " |")
    print("|---|---|" + "---|" * len(ages))
    for name, (g, mp) in comps.items():
        _, allobs = pooled(stores, g, mp)
        rates = per_age(allobs)
        print(f"| {name} | growth | " + " | ".join(_f(rates[a].growth, 3) if a in rates else "—" for a in ages) + " |")
        print(f"| | revision | " + " | ".join(_f(rates[a].revision, 3) if a in rates else "—" for a in ages) + " |")


_RATE_CACHE: dict[tuple[int, tuple[int, int]], tuple[float, float]] = {}


def _rate_of(obs: Sequence[DevObs], age: int) -> tuple[float, float]:
    band = next((b for b in BANDS if b[0] <= age <= b[1]), None)
    if band is None:
        return 0.0, 0.0
    key = (id(obs), band)
    if key not in _RATE_CACHE:
        r = band_rates(obs, [band]).get(band)
        _RATE_CACHE[key] = (r["growth"], r["revision"]) if r else (0.0, 0.0)
    return _RATE_CACHE[key]


def table_predict() -> None:
    """Does a component's own rate beat the pooled-unit rate for predicting its development, held out by league?"""
    stores = load_all()
    comps = {n: components()[n] for n in ("unit (mean stf/mov/ctrl)", "stf", "hra", "ctrl")}
    per = {n: pooled(stores, g, mp)[0] for n, (g, mp) in comps.items()}
    unit = per["unit (mean stf/mov/ctrl)"]
    print("\n## Held-out prediction of the change in CURRENT and POTENTIAL (points), by league: component-specific age-band rate vs the unit rate applied to the component's own gap")
    print("(rates from the other league; error = RMSE of observed minus predicted change, players aged 17-24)")
    print("| component | scored league | n | RMSE current: own rate | unit rate | no development | RMSE potential: own | unit | no change | mean error of growth (pts): own / unit |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for name in ("stf", "hra", "ctrl"):
        for lg in LEAGUES:
            other = [l for l in LEAGUES if l != lg][0]
            test = [x for x in per[name][lg] if 17 <= x.age <= 24]
            res = []
            for kind in ("grow", "cut"):
                e_own = e_unit = e_none = 0.0
                for x in test:
                    og = _rate_of(per[name][other], x.age)
                    ug = _rate_of(unit[other], x.age)
                    idx = 0 if kind == "grow" else 1
                    actual = getattr(x, kind)
                    e_own += (actual - og[idx] * x.gap * x.years) ** 2
                    e_unit += (actual - ug[idx] * x.gap * x.years) ** 2
                    e_none += actual ** 2
                n = len(test)
                res += [(e_own / n) ** .5, (e_unit / n) ** .5, (e_none / n) ** .5]
            bias_own = sum(x.grow - _rate_of(per[name][other], x.age)[0] * x.gap * x.years for x in test) / len(test)
            bias_unit = sum(x.grow - _rate_of(unit[other], x.age)[0] * x.gap * x.years for x in test) / len(test)
            mean_act = sum(x.grow for x in test) / len(test)
            bias_note = f"{bias_own:+.2f} / {bias_unit:+.2f} (mean growth {mean_act:+.2f})"
            print(f"| {name} | {lg} | {len(test)} | " + " | ".join(f"{v:.3f}" for v in res[:3]) + " | " + " | ".join(f"{v:.3f}" for v in res[3:]) + f" | {bias_note} |")


def table_pitchcomp() -> None:
    """Does the arsenal composition (which pitches carry a player's stuff gap) predict stuff development beyond the stuff age rate?

    Tool route: stuff growth = band rate x stuff gap. Pitch route: each pitch moves by its own band rate x its own gap, and
    stuff is re-derived from the sorted top-3 pitches (cross-sectional fit). Rates come from the OTHER league; raw changes
    (no scouting-noise correction) on both sides.
    """
    stores = load_all()
    spec_nn = MeasureSpec(min_n=15, trim_top=0.01, noise=False)
    X, Y = [], []
    for lg, s in stores.items():
        d = s.dates[-1]
        for pid, r in s.rows[d].items():
            v = sorted([norm_continuous(r[c], s.scale) or 0.0 for c in pc.PITCH_COLS], reverse=True)[:3]
            st_ = norm_continuous(r["stf"], s.scale)
            if st_ is not None and v[2] > 0:
                X.append(v)
                Y.append(st_)
    beta, _ = pc.wls(X, Y)
    print(f"\nstuff ~ top-3 pitches (cross-section, pooled): intercept {beta[0]:+.1f}, weights {beta[1]:.2f} / {beta[2]:.2f} / {beta[3]:.2f}")

    def rates(lg: str, getter: Getter, mp: float) -> dict[tuple[int, int], float]:
        hist = CompHistory(stores[lg], getter, mp)
        obs: list[DevObs] = []
        for i, (d0, d1) in enumerate(stores[lg].cycles):
            obs += hist.observations(d0, d1, spec_nn, NoiseModel.none(), i)
        return {b: r["growth"] for b, r in band_rates(obs).items()}

    tool_rate = {lg: rates(lg, tool_getter("stf"), 0.0) for lg in LEAGUES}
    pitch_rate = {lg: {p: rates(lg, pitch_getter([p]), MIN_POT) for p in pc.PITCH_COLS} for lg in LEAGUES}

    def band(age: int) -> Optional[tuple[int, int]]:
        return next((b for b in BANDS if b[0] <= age <= b[1]), None)

    print("| scored league | n | RMSE of stuff change: no development | tool route | pitch route | blend (mean of the two) | mean error: tool / pitch |")
    print("|---|---|---|---|---|---|---|")
    for lg in LEAGUES:
        other = [x for x in LEAGUES if x != lg][0]
        s = stores[lg]
        errs = {"none": 0.0, "tool": 0.0, "pitch": 0.0, "blend": 0.0}
        bias = {"tool": 0.0, "pitch": 0.0}
        n = 0
        for d0, d1 in s.cycles:
            for pid, r0 in s.rows[d0].items():
                r1 = s.rows[d1].get(pid)
                if r1 is None:
                    continue
                b = band(dr._years_between(s.dob[pid], d0))
                if b is None or b[0] > 24:
                    continue
                c0, p0 = norm_continuous(r0["stf"], s.scale), norm_continuous(r0["pot_stf"], s.scale)
                c1 = norm_continuous(r1["stf"], s.scale)
                if c0 is None or p0 is None or c1 is None or p0 - c0 < MIN_GAP:
                    continue
                cur = {k: norm_continuous(r0[k], s.scale) or 0.0 for k in pc.PITCH_COLS}
                pot = {k: norm_continuous(r0["pot_" + k], s.scale) or 0.0 for k in pc.PITCH_COLS}
                tool = tool_rate[other].get(b)
                if tool is None or any(pitch_rate[other][k].get(b) is None for k in pc.PITCH_COLS if pot[k] >= MIN_POT):
                    continue
                after = {k: cur[k] + (pitch_rate[other][k][b] * max(0.0, pot[k] - cur[k]) if pot[k] >= MIN_POT else 0.0) for k in cur}
                f = lambda d: pc.predict(beta, sorted(d.values(), reverse=True)[:3])
                d_pitch, d_tool, act = f(after) - f(cur), tool * (p0 - c0), c1 - c0
                errs["none"] += act ** 2
                errs["tool"] += (act - d_tool) ** 2
                errs["pitch"] += (act - d_pitch) ** 2
                errs["blend"] += (act - (d_tool + d_pitch) / 2) ** 2
                bias["tool"] += act - d_tool
                bias["pitch"] += act - d_pitch
                n += 1
        print(f"| {lg} | {n} | {(errs['none']/n)**.5:.3f} | {(errs['tool']/n)**.5:.3f} | {(errs['pitch']/n)**.5:.3f} | "
              f"{(errs['blend']/n)**.5:.3f} | {bias['tool']/n:+.2f} / {bias['pitch']/n:+.2f} |")


TABLES: dict[str, Callable[[], None]] = {"pitchcomp": table_pitchcomp, "predict": table_predict, "bands": table_bands, "perleague": table_perleague, "closure": table_closure, "age": table_age}

if __name__ == "__main__":
    for name in (sys.argv[1:] or list(TABLES)):
        TABLES[name]()
