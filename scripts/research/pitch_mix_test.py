#!/usr/bin/env python3
"""Does a pitcher's pitch mix change his stuff development beyond the stuff rate? (research check before pitcher step 4)

Hypothesis (Thomas): a pitcher whose stuff potential rests on a slow-developing pitch (changeup) develops stuff more slowly and
busts more often than one with a reliable mix. Phase A's per-pitch test re-derived stuff from per-pitch rates and asked a
different question; this one tests a sub-group effect directly.

Data: frozen baseline-s112, vMLB and PPL, the clean cycles of step 2 (quiet-period, engine-switch and long-gap cycles excluded),
stuff observations from the production measurement (``data.development_rates.collect_tool``: released players stalled,
scouting-noise corrected). Per pitcher-year with a stuff gap >= 3:

    weights   w_i = c_i * max(0, pot_i - cur_i) for the pitcher's three best pitches by potential, c = (.47, .39, .04) (the
              stuff ~ best / second / third pitch fit), normalized to sum 1 (pitcher-years whose top-three pitches have no gap
              are skipped)
    mix_rate  sum_i w_i * rate(pitch type i, age band)   (growth; the same with revision rates for revision)
    x         mix_rate - stuff_rate(age band)
    y         observed stuff growth share per year (revision share per year); top 1 % of y per band trimmed, as in step 2

Rates are gap-weighted trimmed means per age band (17-19, 20-22, 23-24, 25-26) of each pitch type's own development (pitches with
potential >= 40), and of stuff, from the TRAINING data. Regression: y on x with age-band dummies, weights = stuff gap.
Held-out: fit on one league (rates from that league), score the other (rates from the training league); RMSE of y with the
errors centred per test band (so only the slope transfers), with and without x.

Pass rule (decided before running): same sign of the x coefficient in both leagues, pooled |t| > 2, and held-out error of stuff
growth reduced in both directions.

    python3 scripts/research/pitch_mix_test.py
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from typing import Optional, Sequence

import pitcher_common as pc
import pitcher_development as pdv
from statsplusplus.config.ratings import norm_continuous
from statsplusplus.data import development_rates as dr
from statsplusplus.models.development import DevObs

LEAGUES = ("vmlb", "ppl")
BANDS = ((17, 19), (20, 22), (23, 24), (25, 26))
TOP3 = (0.47, 0.39, 0.04)
TYPES = {"fst": "fastball", "snk": "sinker", "sld": "slider", "crv": "curveball", "chg": "changeup", "splt": "splitter",
         "cutt": "cutter", "cir_chg": "other", "scr": "other", "frk": "other", "kncrv": "other", "knbl": "other"}
TYPE_NAMES = ("fastball", "sinker", "slider", "curveball", "changeup", "splitter", "cutter", "other")
MIN_GAP = 3.0
TRIM = 0.01


def band_of(age: int) -> Optional[int]:
    for i, (lo, hi) in enumerate(BANDS):
        if lo <= age <= hi:
            return i
    return None


@dataclass
class Obs:
    lg: str
    pid: int
    band: int
    gap: float
    g: float                        # stuff growth share per year
    r: float                        # stuff revision share per year
    mix: list[tuple[str, float]]    # (pitch type, weight in the stuff gap)
    top2: list[tuple[str, float]]   # (pitch type, gap) of the top two pitches by potential


def _trimmed_rate(obs: Sequence[DevObs], kind: str) -> Optional[float]:
    """Gap-weighted mean share per year with the top 1 % of growth shares trimmed (the step 2 convention)."""
    if len(obs) < 15:
        return None
    sh = sorted(obs, key=lambda x: x.grow / x.gap / x.years)
    keep = sh[: len(sh) - int(len(sh) * TRIM)]
    gap = sum(x.gap for x in keep)
    num = sum((x.grow if kind == "g" else x.cut) / x.years for x in keep)
    return num / gap if gap > 0 else None


def rates_for(stores: dict[str, pdv.RawStore], leagues: Sequence[str]) -> dict[tuple[str, int, str], float]:
    """(pitch type or 'stuff', band, 'g' | 'r') -> rate, from the given leagues."""
    out: dict[tuple[str, int, str], float] = {}
    groups: dict[str, list[str]] = {}
    for col, t in TYPES.items():
        groups.setdefault(t, []).append(col)
    getters = {t: (pdv.pitch_getter(cols), pdv.MIN_POT) for t, cols in groups.items()}
    getters["stuff"] = (pdv.tool_getter("stf"), 0.0)
    for name, (getter, min_pot) in getters.items():
        obs: list[DevObs] = []
        for lg in leagues:
            o, _ = pdv.component_obs(stores[lg], getter, min_pot)
            obs += o
        for b, (lo, hi) in enumerate(BANDS):
            sel = [x for x in obs if lo <= x.age <= hi and x.gap > 0]
            for k in ("g", "r"):
                v = _trimmed_rate(sel, k)
                if v is not None:
                    out[(name, b, k)] = v
    return out


def observations(store: pdv.RawStore, lg: str) -> list[Obs]:
    """Stuff pitcher-years of the production measurement with their pitch mix at the start of the cycle."""
    stuff, _ = dr.collect_tool(store.conn, "stuff", scale=store.scale, cycles=store.cycles, switch_pairs=store.switch_pairs)
    out: list[Obs] = []
    for x in stuff:
        b = band_of(x.age)
        if b is None or x.gap < MIN_GAP:
            continue
        d0 = store.cycles[x.cycle][0]
        row = store.rows.get(d0, {}).get(x.pid)
        if row is None:
            continue
        pitches = []
        for col, t in TYPES.items():
            c, p = norm_continuous(row[col], store.scale), norm_continuous(row["pot_" + col], store.scale)
            if p is not None and p > 20:
                pitches.append((p, t, max(0.0, p - (c or 20.0))))
        pitches.sort(key=lambda z: -z[0])
        top = pitches[:3]
        w = [c * gp for c, (_, _, gp) in zip(TOP3, top)]
        if sum(w) <= 0:
            continue
        mix = [(t, wi / sum(w)) for (_, t, _), wi in zip(top, w)]
        out.append(Obs(lg, x.pid, b, x.gap, x.grow / x.gap / x.years, x.cut / x.gap / x.years, mix,
                       [(t, gp) for _, t, gp in top[:2]]))
    return out


def trim(obs: list[Obs], key: str) -> list[Obs]:
    out = []
    for b in range(len(BANDS)):
        sel = sorted((o for o in obs if o.band == b), key=lambda o: getattr(o, key))
        out += sel[: len(sel) - int(len(sel) * TRIM)]
    return out


def feature(o: Obs, rates: dict[tuple[str, int, str], float], k: str) -> Optional[float]:
    s = rates.get(("stuff", o.band, k))
    if s is None:
        return None
    mix = 0.0
    for t, w in o.mix:
        v = rates.get((t, o.band, k), rates.get(("other", o.band, k)))
        if v is None:
            return None
        mix += w * v
    return mix - s


def design(o: Obs, x: Optional[float]) -> list[float]:
    d = [1.0 if o.band == b else 0.0 for b in range(1, len(BANDS))]
    return d + ([x] if x is not None else [])


def fit(obs: Sequence[Obs], rates: dict[tuple[str, int, str], float], k: str, with_x: bool) -> tuple[list[float], list[float], int]:
    xs, ys, ws = [], [], []
    for o in obs:
        f = feature(o, rates, k)
        if f is None:
            continue
        xs.append(design(o, f if with_x else None))
        ys.append(o.g if k == "g" else o.r)
        ws.append(o.gap)
    b, se = pc.wls(xs, ys, ws)
    return b, se, len(xs)


def heldout_rmse(train: Sequence[Obs], test: Sequence[Obs], rates: dict[tuple[str, int, str], float], k: str) -> tuple[float, float, int]:
    out = []
    for with_x in (False, True):
        b, _, _ = fit(train, rates, k, with_x)
        err: dict[int, list[tuple[float, float]]] = {}
        for o in test:
            f = feature(o, rates, k)
            if f is None:
                continue
            e = (o.g if k == "g" else o.r) - pc.predict(b, design(o, f if with_x else None))
            err.setdefault(o.band, []).append((e, o.gap))
        sq = sw = 0.0
        n = 0
        for es in err.values():
            m = sum(e * w for e, w in es) / sum(w for _, w in es)
            sq += sum(w * (e - m) ** 2 for e, w in es)
            sw += sum(w for _, w in es)
            n += len(es)
        out.append(math.sqrt(sq / sw))
    return out[0], out[1], n


def q(vals: Sequence[float], f: float) -> float:
    s = sorted(vals)
    return s[int(f * (len(s) - 1))]


def main() -> int:
    stores = {lg: pdv.RawStore(lg) for lg in LEAGUES}
    rates = {lg: rates_for(stores, [lg]) for lg in LEAGUES}
    rates["pooled"] = rates_for(stores, list(LEAGUES))
    obs = {lg: observations(stores[lg], lg) for lg in LEAGUES}
    print("## Rates used (gap-weighted trimmed share per year; growth / revision), pooled vMLB + PPL")
    print("| type | " + " | ".join(f"{lo}-{hi}" for lo, hi in BANDS) + " |")
    print("|---|" + "---|" * len(BANDS))
    for t in ("stuff",) + TYPE_NAMES:
        cells = [f"{rates['pooled'].get((t, b, 'g'), float('nan')):+.3f} / {rates['pooled'].get((t, b, 'r'), float('nan')):+.3f}" for b in range(len(BANDS))]
        print(f"| {t} | " + " | ".join(cells) + " |")
    print(f"\npitcher-years: vMLB {len(obs['vmlb'])}, PPL {len(obs['ppl'])}")

    for k, label in (("g", "growth"), ("r", "revision")):
        print(f"\n## Stuff {label} share on (mix_rate - stuff_rate), age-band dummies, weights = stuff gap")
        print("| fit | n | coefficient (se) | t | sd of x | effect of 1 sd of x on the share |")
        print("|---|---|---|---|---|---|")
        for name, data, rr in (("vMLB", obs["vmlb"], rates["vmlb"]), ("PPL", obs["ppl"], rates["ppl"]),
                               ("pooled", obs["vmlb"] + obs["ppl"], rates["pooled"])):
            d = trim(data, k)
            b, se, n = fit(d, rr, k, True)
            xs = [f for o in d if (f := feature(o, rr, k)) is not None]
            mu = sum(xs) / len(xs)
            sd = math.sqrt(sum((v - mu) ** 2 for v in xs) / len(xs))
            print(f"| {name} | {n} | {b[-1]:+.3f} ({se[-1]:.3f}) | {b[-1] / se[-1]:+.1f} | {sd:.3f} | {b[-1] * sd:+.4f} |")
        print("\nHeld out (rates and fit from the training league; errors centred per test band):")
        print("| train -> test | n test | RMSE band only | RMSE + x | error removed |")
        print("|---|---|---|---|---|")
        for tr, te in (("vmlb", "ppl"), ("ppl", "vmlb")):
            r0, r1, n = heldout_rmse(trim(obs[tr], k), trim(obs[te], k), rates[tr], k)
            print(f"| {tr} -> {te} | {n} | {r0:.4f} | {r1:.4f} | {100 * (r0 - r1) / r0:+.2f}% |")

    print("\n## Sub-groups: pitchers whose top-two-pitch potential gap is >= 50 % one pitch type, vs everyone else in the band")
    print("Stuff growth share per year (gap-weighted mean; P10 / P50 / P90 of the per-player share), pooled vMLB + PPL; 'stall' = share <= .02;")
    print("'cut' = revision share <= -.25 (a big potential cut).")
    print("| type | band | n group (vMLB / PPL) | mean group | mean rest | P10 / P50 / P90 group | P10 / P50 / P90 rest | stall group / rest | cut group / rest |")
    print("|---|---|---|---|---|---|---|---|---|")
    allobs = trim(obs["vmlb"] + obs["ppl"], "g")
    for t in ("changeup",) + tuple(x for x in TYPE_NAMES if x != "changeup"):
        for b, (lo, hi) in enumerate(BANDS):
            band = [o for o in allobs if o.band == b]

            def share(o: Obs) -> float:
                tot = sum(gp for _, gp in o.top2)
                return sum(gp for tt, gp in o.top2 if tt == t) / tot if tot > 0 else 0.0
            grp = [o for o in band if share(o) >= 0.5]
            rest = [o for o in band if share(o) < 0.5]
            if len(grp) < 20:
                continue
            gm = sum(o.g * o.gap for o in grp) / sum(o.gap for o in grp)
            rm = sum(o.g * o.gap for o in rest) / sum(o.gap for o in rest)
            f3 = lambda xs: "/".join(f"{q([o.g for o in xs], f):+.2f}" for f in (.1, .5, .9))       # noqa: E731
            st = lambda xs: sum(o.g <= .02 for o in xs) / len(xs)                                     # noqa: E731
            ct = lambda xs: sum(o.r <= -.25 for o in xs) / len(xs)                                    # noqa: E731
            nv, npl = sum(o.lg == "vmlb" for o in grp), sum(o.lg == "ppl" for o in grp)
            print(f"| {t} | {lo}-{hi} | {len(grp)} ({nv} / {npl}) | {gm:+.3f} | {rm:+.3f} | {f3(grp)} | {f3(rest)} | "
                  f"{st(grp):.2f} / {st(rest):.2f} | {ct(grp):.2f} / {ct(rest):.2f} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
