#!/usr/bin/env python3
"""Does one-year development scale with the remaining gap? (report only; STATUS 3gg Step 3)

Reads a golden copy (``--golden``; ``mode=ro``) and, per league (vMLB, PPL primary; eMLB reference) and player type, the
clean one-year cycles of the D3 measurement (``development_rates.collect`` / ``collect_tool``, engine-switch and long-gap
cycles excluded, scouting-noise mean correction per gap band applied, cycles one year apart within a month as
``dev_coverage.py``), the same population the development rows are measured from (the top ``trim_top`` of growth shares
per age dropped, as the rows).

Per age band (``PITCHER_JOINT_BANDS``), with age fixed effects inside the band, OLS of

- the absolute annual change (current: ``grow / years``; potential: ``cut / years``) on the starting gap, and
- the annual share of the gap (``grow / gap / years``, ``cut / gap / years``) on the starting gap,

with 90% CIs from a bootstrap over players. Proportional scaling: share slope ~ 0 and absolute slope ~ the band's mean
share (``ratio`` = absolute slope / mean share ~ 1). Constant absolute change: absolute slope ~ 0 (``ratio`` ~ 0). The
share slope is shown per one sd of the band's gap. Hitters: the bat unit; pitchers: stuff, the league's movement tool and
control, each its own gap.

    python3 scripts/research/gap_scaling.py --golden golden-pos-H2 --out F
"""
from __future__ import annotations

import argparse
import random
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev_coverage as dc  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.evaluation.constants import PITCHER_JOINT_BANDS  # noqa: E402
from statsplusplus.evaluation.development import gap_band  # noqa: E402
from statsplusplus.models.development import DevObs, MeasureSpec  # noqa: E402

LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
N_BOOT = 200


def _trim(obs: Sequence[DevObs], trim_top: float) -> list[DevObs]:
    by_age: dict[int, list[DevObs]] = defaultdict(list)
    for x in obs:
        if x.gap > 0:
            by_age[x.age].append(x)
    out: list[DevObs] = []
    for xs in by_age.values():
        xs.sort(key=lambda x: x.grow / x.gap / x.years)
        out += xs[: len(xs) - int(len(xs) * trim_top)]
    return out


def _slope(pts: Sequence[tuple[int, float, float]]) -> float:
    """OLS slope of y on x with age fixed effects: pts = (age, x, y)."""
    by: dict[int, list[tuple[float, float]]] = defaultdict(list)
    for a, x, y in pts:
        by[a].append((x, y))
    sxy = sxx = 0.0
    for v in by.values():
        mx, my = st.mean(p[0] for p in v), st.mean(p[1] for p in v)
        sxy += sum((x - mx) * (y - my) for x, y in v)
        sxx += sum((x - mx) ** 2 for x, _ in v)
    return sxy / sxx if sxx > 0 else float("nan")


def _boot(obs: Sequence[DevObs], f: Callable[[Sequence[DevObs]], float], seed: int) -> tuple[float, float]:
    by: dict[int, list[DevObs]] = defaultdict(list)
    for x in obs:
        by[x.pid].append(x)
    pids = list(by)
    rng = random.Random(seed)
    vals = []
    for _ in range(N_BOOT):
        smp = [x for p in (rng.choice(pids) for _ in pids) for x in by[p]]
        vals.append(f(smp))
    vals.sort()
    return vals[int(0.05 * N_BOOT)], vals[int(0.95 * N_BOOT) - 1]


def band_rows(label: str, obs: Sequence[DevObs], side: str, noise: Any = None) -> list[str]:
    """Table rows of one rating for one side ("current" / "potential" / "potential, noise-corrected": the potential change
    minus the noise model's mean revision share of the gap band times the gap, as the measurement does for current)."""
    out = []
    if side == "current":
        def val(x: DevObs) -> float:
            return x.grow
    elif side == "potential":
        def val(x: DevObs) -> float:
            return x.cut
    else:
        def val(x: DevObs) -> float:
            if noise is None or not noise.revision_share:
                return x.cut
            return x.cut - noise.revision_share[gap_band(x.gap, noise.edges)] * x.gap
    for lo, hi in PITCHER_JOINT_BANDS:
        sel = [x for x in obs if lo <= x.age <= hi]
        if len(sel) < 40:
            continue
        gsd = st.pstdev(x.gap for x in sel)

        def abs_s(s: Sequence[DevObs]) -> float:
            return _slope([(x.age, x.gap, val(x) / x.years) for x in s])

        def share_s(s: Sequence[DevObs]) -> float:
            return _slope([(x.age, x.gap, val(x) / x.gap / x.years) for x in s]) * gsd

        def ratio(s: Sequence[DevObs]) -> float:
            m = sum(val(x) / x.years for x in s) / sum(x.gap for x in s)   # gap-weighted mean share (the rows' mean)
            return abs_s(s) / m if m else float("nan")
        a, ac = abs_s(sel), _boot(sel, abs_s, 1)
        s_, sc = share_s(sel), _boot(sel, share_s, 2)
        m = sum(val(x) / x.years for x in sel) / sum(x.gap for x in sel)
        r, rc = ratio(sel), _boot(sel, ratio, 3)
        out.append(f"| {label} | {side} | {lo}-{hi} | {len(sel)} ({len({x.pid for x in sel})}) | {st.mean(x.gap for x in sel):.3g} "
                   f"(sd {gsd:.3g}) | {m:+.3f} | {a:+.3f} [{ac[0]:+.3f}, {ac[1]:+.3f}] | {s_:+.3f} [{sc[0]:+.3f}, {sc[1]:+.3f}] | "
                   f"{r:+.2f} [{rc[0]:+.2f}, {rc[1]:+.2f}] |")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", default="golden-pos-H2")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    spec = MeasureSpec()
    out = [f"# One-year development vs remaining gap ({a.golden}; report only)", "",
           "Definitions in the header of `gap_scaling.py`. Mean share = gap-weighted mean annual share (the rows' mean). "
           "Share slope = change in the annual share per one sd of the band's gap. Ratio = absolute slope / mean share "
           "(1 = proportional to the gap, 0 = constant absolute change). 90% CIs, bootstrap over players.", ""]
    head = ("| rating | side | ages | n (players) | mean gap | mean share | absolute slope [90%] | share slope per sd gap [90%] | "
            "ratio [90%] |\n|---|---|---|---|---|---|---|---|---|")
    for lg, label in LEAGUES:
        L = dc.League(a.golden, lg)
        out += [f"## {label}", ""]
        c = dr.collect(L.conn, dr.HITTER, scale=L.scale, woba_fit=L.fit, spec=spec, switch_pairs=L.pairs)
        keep = {i for i, cyc in enumerate(c.cycles) if dc._month_ok(*cyc)}
        hobs = _trim([x for x in c.obs if x.cycle in keep], spec.trim_top)
        out += [f"Hitters (bat unit): {len(hobs)} player-years.", "", head]
        if hobs:
            out += (band_rows("bat", hobs, "current") + band_rows("bat", hobs, "potential")
                    + band_rows("bat", hobs, "potential, noise-corrected", c.noise))
        else:
            out.append("| bat | - | - | no usable cycle | | | | | |")
        pc = dr.collect(L.conn, dr.PITCHER, scale=L.scale, spec=spec, switch_pairs=L.pairs)
        pkeep = [cyc for cyc in pc.cycles if dc._month_ok(*cyc)]
        space = (L.ctx.tool_weights or {}).get("pitcher_run_space") or {}
        mtool = space.get("movement_tool") if space.get("movement_tool") in ("hra", "movement") else "movement"
        out += ["", f"Pitchers (stuff, {mtool}, control): each rating against its own gap.", "", head]
        noises: list[tuple[str, Any]] = [("bat", c.noise)] if hobs else []
        for tool in ("stuff", str(mtool), "control"):
            raw, tnoise = (dr.collect_tool(L.conn, tool, scale=L.scale, cycles=pkeep, switch_pairs=L.pairs, spec=spec)
                           if pkeep else ([], None))
            tobs = _trim(raw, spec.trim_top)
            if not tobs:
                out.append(f"| {tool} | - | - | no usable cycle | | | | | |")
                continue
            noises.append((tool, tnoise))
            out += (band_rows(tool, tobs, "current") + band_rows(tool, tobs, "potential")
                    + band_rows(tool, tobs, "potential, noise-corrected", tnoise))
        if noises:
            out += ["", "Noise models (mean share of the gap per cycle on zero-development snapshot pairs, by gap band; the "
                        "measurement corrects current by it, potential is not corrected):", ""]
            for name, nm in noises:
                out.append(f"- {name}: gap band edges {tuple(round(v, 3) for v in nm.edges)}, current "
                           f"{tuple(round(v, 3) for v in nm.growth_share)}, potential "
                           f"{tuple(round(v, 3) for v in nm.revision_share)}")
        out.append("")
    Path(a.out).write_text("\n".join(out) + "\n")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
