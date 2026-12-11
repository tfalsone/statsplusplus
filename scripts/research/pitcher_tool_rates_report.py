#!/usr/bin/env python3
"""Pitcher development by tool: the prior, V-D1 coverage per tool, V-D2 correlations, and the blended rates (frozen, read-only).

Step 2 of ``.kiro/specs/pitcher-evaluation/``. Uses the production measurement
(``statsplusplus.data.development_rates.measure_pitcher_tools``) on the frozen leagues of a baseline.

    prior     pool vMLB + PPL seasons into PITCHER_TOOL_PRIOR (prints a summary; --write regenerates
              src/statsplusplus/evaluation/development_prior_tools.py)
    validate  V-D1: do the predicted per-age P10 / P50 / P90 of growth and revision cover the realized shares, per tool
              (V1 time holdout PPL 1954 <-> 1955 and a vMLB split by player id, V2 league holdout)
    corr      V-D2: measured correlation of stuff / movement / control growth (and revision) per league and age band, for
              each movement definition, and how well the kept sample reproduces it
    league    the rates each league runs on through the service reader (--baseline <snapshot> reads its stored files)

    python3 scripts/research/pitcher_tool_rates_report.py prior [--write] [--baseline baseline-s112]
    python3 scripts/research/pitcher_tool_rates_report.py validate [--detail]
    python3 scripts/research/pitcher_tool_rates_report.py corr
    python3 scripts/research/pitcher_tool_rates_report.py league [--baseline pe2-after]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.evaluation import constants as K  # noqa: E402
from statsplusplus.evaluation import development as dev  # noqa: E402
from statsplusplus.evaluation import development_tools as dt  # noqa: E402
from statsplusplus.models.development import DevObs, MeasureSpec, SeasonAgeRates  # noqa: E402

BASE = ROOT / "data" / "baselines"
PRIMARY = ("vmlb", "ppl")
NAMES = {"vmlb": "vMLB", "ppl": "PPL"}
TOOLS = K.PITCHER_TOOLS
BANDS = K.DEVELOPMENT_AGE_BANDS
PRIOR_PATH = ROOT / "src" / "statsplusplus" / "evaluation" / "development_prior_tools.py"


def _open(baseline: str, lg: str) -> tuple[sqlite3.Connection, str]:
    fz = BASE / baseline / "frozen" / lg
    ctx = load_evaluation_context(fz)
    return sqlite3.connect(f"file:{fz / 'league.db'}?mode=ro", uri=True), ctx.ratings_scale


class Measured:
    """One league's pitcher measurement: unit cycles, per-tool observations, per-tool seasons, joint rows."""

    def __init__(self, baseline: str, lg: str) -> None:
        self.lg = lg
        conn, scale = _open(baseline, lg)
        self.spec = MeasureSpec()
        pairs = dr.league_switch_pairs(conn, scale=scale, woba_fit=None)
        unit = dr.measure_type(conn, dr.PITCHER, scale=scale, switch_pairs=pairs, n_boot=0)
        self.status = unit.status
        self.cycles = [(c.start, c.end) for c in unit.cycles]
        self.seasons_of = [dr.cycle_season(conn, *c) for c in self.cycles]
        self.seasons = sorted(set(self.seasons_of))
        self.obs: dict[str, list[DevObs]] = {}
        self.noise = {}
        if unit.status == "learned":
            for t in TOOLS:
                self.obs[t], self.noise[t] = dr.collect_tool(conn, t, scale=scale, cycles=self.cycles, switch_pairs=pairs)
            self.tools, self.joint = dr.measure_pitcher_tools(conn, scale=scale, cycles=self.cycles, switch_pairs=pairs)
        else:
            self.tools, self.joint = {}, ()

    def by_season(self, tool: str, y: int) -> list[DevObs]:
        idx = {i for i, s in enumerate(self.seasons_of) if s == y}
        return [x for x in self.obs[tool] if x.cycle in idx]

    def rates(self, tool: str, obs: list[DevObs]) -> dict[int, SeasonAgeRates]:
        return dev.season_age_rates(obs, self.spec, self.noise[tool])

    def season_rates(self, tool: str, y: int) -> dict[int, SeasonAgeRates]:
        return self.rates(tool, self.by_season(tool, y))


# ---------------------------------------------------------------------------
# prior
# ---------------------------------------------------------------------------

def _fq(q: dict[str, float]) -> str:
    return "{" + ", ".join(f'"{k}": {v:.4f}' for k, v in q.items()) + "}"


def _ages_block(pooled: dict[int, Any], indent: str) -> list[str]:
    rows = []
    for a, r in pooled.items():
        rows.append(f'{indent}{a}: {{"growth": {r.growth:.4f}, "revision": {r.revision:.4f}, "n_seasons": {r.n_seasons}, '
                    f'"n_obs": {r.n_obs}, "n_players": {r.n_players},')
        rows.append(f'{indent}    "growth_q": {_fq(r.growth_q)},')
        rows.append(f'{indent}    "revision_q": {_fq(r.revision_q)}}},')
    return rows


def _points(rows: tuple[tuple[float, ...], ...], indent: str) -> list[str]:
    out = []
    for i in range(0, len(rows), 2):
        out.append(indent + " ".join("(" + ", ".join(f"{v:.4f}" for v in r) + ")," for r in rows[i:i + 2]))
    return out


def _joint_mix(m: dict[str, Measured], leagues: tuple[str, ...], mt: str, band: str) -> Optional[tuple[int, tuple[tuple[float, ...], ...]]]:
    parts: list[tuple[float, Any]] = []
    n_obs = 0
    for lg in leagues:
        for j in m[lg].joint:
            if j.movement_tool == mt and j.band == band:
                for s in j.seasons:
                    parts.append((1.0, s.points))
                    n_obs += s.n_obs
    if not parts:
        return None
    return n_obs, dt.mix_joint(parts, K.PITCHER_JOINT_N)


def _vals(vals: tuple[float, ...], indent: str) -> list[str]:
    out = []
    for i in range(0, len(vals), 16):
        out.append(indent + " ".join(f"{v:.4f}," for v in vals[i:i + 16]))
    return out


def _marginals_block(m: dict[str, Measured], leagues: tuple[str, ...], indent: str) -> list[str]:
    """Per tool and band: the equal-weight-per-season mixture of the leagues' season marginals (growth and revision)."""
    out: list[str] = []
    for t in TOOLS:
        out.append(f'{indent}"{t}": {{')
        for lo, hi in K.PITCHER_JOINT_BANDS:
            band = dt.band_label(lo, hi)
            seas = [mg for lg in leagues for mg in m[lg].tools[t].marginals if mg.band == band and mg.age is None]
            if not seas:
                continue
            g = dt.mix_marginals([(1.0, mg.growth) for mg in seas])
            r = dt.mix_marginals([(1.0, mg.revision) for mg in seas])
            out.append(f'{indent}    "{band}": {{"n_obs": {sum(mg.n_obs for mg in seas)}, "n_seasons": {len(seas)}, "growth": (')
            out += _vals(g, indent + "        ")
            out.append(f"{indent}    ), \"revision\": (")
            out += _vals(r, indent + "        ")
            out.append(f"{indent}    )}},")
            # Rates version 8: per age, each season's marginal at that age where it had enough players, else its band's;
            # written only where at least one season had its own (else the reader uses the band's entry above).
            for a in range(lo, hi + 1):
                parts, n_obs, n_own = [], 0, 0
                for lg in leagues:
                    for season in sorted({mg.season for mg in m[lg].tools[t].marginals if mg.band == band}):
                        sm = {mg.age: mg for mg in m[lg].tools[t].marginals if mg.band == band and mg.season == season}
                        pick = sm.get(a) or sm.get(None)
                        if pick is None:
                            continue
                        parts.append(pick)
                        if pick.age == a:
                            n_own += 1
                            n_obs += pick.n_obs
                if not n_own:
                    continue
                g = dt.mix_marginals([(1.0, mg.growth) for mg in parts])
                r = dt.mix_marginals([(1.0, mg.revision) for mg in parts])
                out.append(f'{indent}    "{a}": {{"n_obs": {n_obs}, "n_seasons": {len(parts)}, "n_age_seasons": {n_own}, "growth": (')
                out += _vals(g, indent + "        ")
                out.append(f"{indent}    ), \"revision\": (")
                out += _vals(r, indent + "        ")
                out.append(f"{indent}    )}},")
        out.append(f"{indent}}},")
    return out


def prior_literal(baseline: str, m: dict[str, Measured]) -> str:
    out = ['"""The pitcher common prior by tool (generated; do not edit by hand).',
           "",
           "Written by ``scripts/research/pitcher_tool_rates_report.py prior --write`` from the",
           "pooled vMLB and PPL seasons of the frozen baseline, with equal weight per season. Per tool (stuff, movement, HRA,",
           "control): per-age rates and between-season spread; per movement definition and age band: a joint sample of",
           f"{K.PITCHER_JOINT_N} equal-weight player-year rows (g_S, r_S, g_M, r_M, g_C, r_C). ``leave_one_out`` holds the same",
           "built without one source league's seasons (a source league blends against it). Read by",
           "``evaluation.development_tools.pitcher_tool_rates``. Design: ``.kiro/specs/pitcher-evaluation/design.md`` 5.1.",
           '"""',
           "", "from __future__ import annotations", "", "from typing import Any", "",
           "# fmt: off",
           "PITCHER_TOOL_PRIOR: dict[str, Any] = {",
           '    "version": 3,   # 2: per-tool empirical marginals (rates version 7); 3: per-age marginals (rates version 8)',
           '    "method": "Per-season trimmed-mean rates of each pitcher rating on its own gap (top 1% of gainers dropped, scouting-noise '
           'corrected, released players stalled) over the usable cycles of the unit measurement, equal weight per season. Joint samples: '
           'player-years with all three tools (stuff, movement tool, control) having a gap of at least 3 points, evenly spaced by rank of '
           'summed growth, season samples mixed with equal weight.",',
           '    "sources": (']
    for src in K.DEVELOPMENT_PRIOR["sources"]:
        out.append(f"        {src!r},")
    out += ["    ),", '    "tools": {']
    league_lists = {t: [m[lg].season_rates(t, y) for lg in PRIMARY for y in m[lg].seasons] for t in TOOLS}
    for t in TOOLS:
        pooled = dev.pool_seasons(league_lists[t])
        spread = dev.between_season_spread([[m[lg].season_rates(t, y) for y in m[lg].seasons] for lg in PRIMARY], BANDS)
        out.append(f'        "{t}": {{"ages": {{')
        out += _ages_block(pooled, "            ")
        out.append("        }, \"spread\": {")
        for sp in spread:
            out.append(f'            "{sp.band}": {{"growth_sd": {sp.growth_sd:.4f}, "revision_sd": {sp.revision_sd:.4f}, "dof": {sp.dof}}},')
        out.append("        }},")
    out += ["    },", '    "marginals": {']
    out += _marginals_block(m, PRIMARY, "        ")
    out += ["    },", '    "joint": {']
    for mt in K.PITCHER_MOVEMENT_TOOLS:
        out.append(f'        "{mt}": {{')
        for lo, hi in K.PITCHER_JOINT_BANDS:
            band = dt.band_label(lo, hi)
            r = _joint_mix(m, PRIMARY, mt, band)
            if r is None:
                continue
            out.append(f'            "{band}": {{"n_obs": {r[0]}, "points": (')
            out += _points(r[1], "                ")
            out.append("            )},")
        out.append("        },")
    out += ["    },", '    "leave_one_out": {']
    for lg in PRIMARY:
        others = tuple(x for x in PRIMARY if x != lg)
        out.append(f'        "{NAMES[lg]}": {{"tools": {{')
        for t in TOOLS:
            pooled = dev.pool_seasons([m[o].season_rates(t, y) for o in others for y in m[o].seasons])
            out.append(f'            "{t}": {{"ages": {{')
            out += _ages_block(pooled, "                ")
            out.append("            }},")
        out.append("        }, \"marginals\": {")
        out += _marginals_block(m, others, "            ")
        out.append("        }, \"joint\": {")
        for mt in K.PITCHER_MOVEMENT_TOOLS:
            out.append(f'            "{mt}": {{')
            for lo, hi in K.PITCHER_JOINT_BANDS:
                band = dt.band_label(lo, hi)
                r = _joint_mix(m, others, mt, band)
                if r is None:
                    continue
                out.append(f'                "{band}": {{"n_obs": {r[0]}, "points": (')
                out += _points(r[1], "                    ")
                out.append("                )},")
            out.append("            },")
        out.append("        }},")
    out += ["    },", "}", "# fmt: on", ""]
    return "\n".join(out)


def cmd_prior(args: argparse.Namespace) -> int:
    m = {lg: Measured(args.baseline, lg) for lg in PRIMARY}
    text = prior_literal(args.baseline, m)
    if args.write:
        PRIOR_PATH.write_text(text)
        print(f"wrote {PRIOR_PATH} ({len(text) // 1024} KB)")
    print("Pooled prior growth / revision per year (share of the tool's own gap), by age band, with the seasons behind them:")
    print("| tool | 17-19 | 20-22 | 23-24 | 25-26 |")
    print("|---|---|---|---|---|")
    for t in TOOLS:
        pooled = dev.pool_seasons([m[lg].season_rates(t, y) for lg in PRIMARY for y in m[lg].seasons])
        cells = []
        for lo, hi in K.PITCHER_JOINT_BANDS:
            ages = [a for a in range(lo, hi + 1) if a in pooled]
            g = sum(pooled[a].growth * pooled[a].n_obs for a in ages) / max(1, sum(pooled[a].n_obs for a in ages))
            r = sum(pooled[a].revision * pooled[a].n_obs for a in ages) / max(1, sum(pooled[a].n_obs for a in ages))
            cells.append(f"{g:+.3f} / {r:+.3f}")
        print(f"| {t} | " + " | ".join(cells) + " |")
    return 0


# ---------------------------------------------------------------------------
# validate: V-D1 per tool
# ---------------------------------------------------------------------------

def _blend(prior_seasons: list[dict[int, SeasonAgeRates]], league: list[dict[int, SeasonAgeRates]]) -> tuple[dict[int, Any], float]:
    return dev.blend_league(dev.pool_seasons(prior_seasons), league, K.DEVELOPMENT_BLEND_S0, K.DEVELOPMENT_MIN_PLAYERS)


def _cells(r: dict[str, Any], tol: float) -> tuple[int, list[str]]:
    ok, misses = 0, []
    for metric in ("growth", "revision"):
        for name, nominal in dev.COVERAGE_LEVELS:
            lo, hi = r[f"{metric}_{name}"]
            if dev.interval_miss(lo, hi, nominal) <= tol / 100:
                ok += 1
            else:
                misses.append(f"{metric[0]}{name[1:]}")
    return ok, misses


def cmd_validate(args: argparse.Namespace) -> int:
    m = {lg: Measured(args.baseline, lg) for lg in PRIMARY}
    v, p = m["vmlb"], m["ppl"]
    bands = BANDS
    rows: list[tuple[str, str, str, float, dict[str, dict[str, Any]], dict[str, Any]]] = []
    for t in TOOLS:
        spread = {sp.band: sp for sp in dev.between_season_spread([[m[lg].season_rates(t, y) for y in m[lg].seasons] for lg in PRIMARY], bands)}

        def add(check: str, label: str, tol: float, cov: dict[str, dict[str, Any]]) -> None:
            rows.append((t, check, label, tol, cov, spread))

        for tr, te in ((1954, 1955), (1955, 1954)):
            train = p.season_rates(t, tr)
            bl, w = _blend([v.season_rates(t, y) for y in v.seasons], [train])
            for name, rates in ((f"PPL {tr}->{te} own season only", dev.pool_seasons([train])), (f"PPL {tr}->{te} blend (w={w:.2f})", bl)):
                add("V1", name, 5, dev.quantile_coverage(p.by_season(t, te), rates, bands, p.spec))
        for par in (0, 1):
            seas = v.seasons[0]
            tr_obs = [x for x in v.by_season(t, seas) if x.pid % 2 == par]
            te_obs = [x for x in v.by_season(t, seas) if x.pid % 2 != par]
            train = v.rates(t, tr_obs)
            bl, w = _blend([p.season_rates(t, y) for y in p.seasons], [train])
            for name, rates in ((f"vMLB split {par}->{1 - par} own half only", dev.pool_seasons([train])), (f"vMLB split {par}->{1 - par} blend (w={w:.2f})", bl)):
                add("V1", name, 5, dev.quantile_coverage(te_obs, rates, bands, v.spec))
        for src, dst in (("vmlb", "ppl"), ("ppl", "vmlb")):
            pri = dev.pool_seasons([m[src].season_rates(t, y) for y in m[src].seasons])
            for y in m[dst].seasons:
                add("V2", f"{src} prior -> {dst} {y}", 10, dev.quantile_coverage(m[dst].by_season(t, y), pri, bands, m[dst].spec))
    print("V-D1: coverage cells = growth / revision x P10 / P50 / P90 of the predicted per-age quantiles; a cell passes when its")
    print("nominal level lies within the tolerance of the realized coverage range (V1 +-5 points, V2 +-10). Mean z = (predicted -")
    print("realized mean growth) / between-season sd of the band (flag only; PPL's one season pair is the only spread estimate).\n")
    labels = [f"{lo}-{hi}" for lo, hi in bands] + ["all"]
    print(f"{'tool':8} {'chk':3} {'prediction':40} {'tol':>3}  " + "  ".join(f"{b:>9}" for b in labels) + "  max|z|")
    for t, check, label, tol, cov, spread in rows:
        cells, zs = [], []
        for b in labels:
            if b not in cov:
                cells.append(f"{'-':>9}")
                continue
            ok, misses = _cells(cov[b], tol)
            cells.append((f"{ok}/6 " + ",".join(misses)).rjust(9)[:9] if misses else f"{ok}/6".rjust(9))
            sd, gd = spread.get(b), cov[b]["growth_mean_diff"]
            if b != "all" and sd and sd.growth_sd > 0 and gd is not None:
                zs.append(abs(gd / sd.growth_sd))
        print(f"{t:8} {check:3} {label:40} {tol:>3}  " + "  ".join(cells) + (f"  {max(zs):.1f}" if zs else ""))
    # summary: share of cells passing by check and by tool
    print("\nCells passing (all bands except 'all'; V1 +-5, V2 +-10):")
    print("| tool | V1 own-only | V1 blend | V2 |")
    print("|---|---|---|---|")
    for t in TOOLS:
        out = []
        for key in (lambda r: r[1] == "V1" and "own" in r[2], lambda r: r[1] == "V1" and "blend" in r[2], lambda r: r[1] == "V2"):
            tot = ok = 0
            for r in (x for x in rows if x[0] == t and key(x)):
                for b in labels[:-1]:
                    if b in r[4]:
                        o, _ = _cells(r[4][b], r[3])
                        ok += o
                        tot += 6
            out.append(f"{ok}/{tot}")
        print(f"| {t} | " + " | ".join(out) + " |")
    return 0


# ---------------------------------------------------------------------------
# corr: V-D2
# ---------------------------------------------------------------------------

def cmd_corr(args: argparse.Namespace) -> int:
    print("V-D2: correlation between the tools' annual growth shares (and revision shares) over every player-year with all three tools")
    print("developing (gap >= 3 points in each), per league and age band; 'kept' = the correlation of the 128-row sample the model keeps")
    print("(season samples pooled with equal weight), and the largest gap between the two.\n")
    for mt in K.PITCHER_MOVEMENT_TOOLS:
        print(f"### movement tool = {mt}")
        print("| league | band | n player-years (players) | growth S-M | S-C | M-C | revision S-M | S-C | M-C | kept sample max |diff| growth / revision |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for lg in ("vmlb", "ppl", "emlb"):
            mm = Measured(args.baseline, lg)
            if mm.status != "learned":
                print(f"| {lg} | all | no usable cycle: no measurement (runs on the prior) | | | | | | | |")
                continue
            for j in mm.joint:
                if j.movement_tool != mt:
                    continue
                kept = dt.mix_joint([(1.0, s.points) for s in j.seasons], K.PITCHER_JOINT_N)
                kg, kr = dt.correlations(kept)
                dg = max(abs(kg[k] - j.corr_growth[k]) for k in kg)
                dr_ = max(abs(kr[k] - j.corr_revision[k]) for k in kr)
                g, r = j.corr_growth, j.corr_revision
                print(f"| {lg} | {j.band} | {j.n_obs} ({j.n_players}) | {g['stuff-movement']:+.2f} | {g['stuff-control']:+.2f} | {g['movement-control']:+.2f} | "
                      f"{r['stuff-movement']:+.2f} | {r['stuff-control']:+.2f} | {r['movement-control']:+.2f} | {dg:.2f} / {dr_:.2f} |")
        # pooled over the two primary leagues, observation-weighted
        print()
    return 0


# ---------------------------------------------------------------------------
# league: the service reader
# ---------------------------------------------------------------------------

def cmd_league(args: argparse.Namespace) -> int:
    from statsplusplus.evaluation.service import pitcher_tool_rates
    for lg in ("vmlb", "ppl", "emlb"):
        fz = BASE / args.baseline / "frozen" / lg
        snap = BASE / args.baseline / f"{lg}_development_rates.json"
        ctx = load_evaluation_context(fz)
        if snap.exists():
            from dataclasses import replace
            ctx = replace(ctx, development_rates=json.loads(snap.read_text()))
        r = pitcher_tool_rates(ctx)
        print(f"\n## {lg}: movement tool {r.movement_tool}, status {r.status}, notes {list(r.notes)}")
        print("| tool | status | S | w | growth 17-19 | 20-22 | 23-24 | 25-26 | joint source by band |")
        print("|---|---|---|---|---|---|---|---|---|")
        for slot, t in r.tools.items():
            cells = []
            for lo, hi in K.PITCHER_JOINT_BANDS:
                ages = [t.ages[a] for a in range(lo, hi + 1) if a in t.ages]
                cells.append(f"{sum(a.growth for a in ages) / len(ages):+.3f}" if ages else "—")
            print(f"| {slot} | {t.status} | {t.seasons} | {t.w:.2f} | " + " | ".join(cells) + f" | {r.joint_source} |")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("prior", "validate", "corr", "league"):
        s = sub.add_parser(name)
        s.add_argument("--baseline", default="baseline-s112")
        if name == "prior":
            s.add_argument("--write", action="store_true")
        if name == "validate":
            s.add_argument("--detail", action="store_true")
    args = p.parse_args()
    return {"prior": cmd_prior, "validate": cmd_validate, "corr": cmd_corr, "league": cmd_league}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
