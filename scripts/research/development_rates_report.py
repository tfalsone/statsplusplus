#!/usr/bin/env python3
"""Development-rate measurement report on a frozen baseline (read-only).

Runs ``statsplusplus.data.development_rates`` against the frozen league DBs of an
``eval_baseline`` snapshot (opened ``mode=ro``) and prints tables:

    gate     the Session 117 research method reproduces data/baselines/clean_leagues.json
    compare  old method vs the revised default vs "exclude switch cycles", per-cycle closure, diagnostics
    prior    pool vMLB + PPL seasons into DEVELOPMENT_PRIOR (prints the literal; --write patches constants.py)
    validate V1 time holdout and V2 league holdout coverage of the predicted quantiles (design.md 4.5), per league and age band
    league   the blended rates a league runs on (prior + own seasons), per age, with season-break flags

Usage:
    python3 scripts/research/development_rates_report.py gate [--baseline baseline-s112]
    python3 scripts/research/development_rates_report.py compare [--leagues vmlb ppl emlb] [--n-boot 200]
    python3 scripts/research/development_rates_report.py prior [--baseline baseline-s112] [--write]
    python3 scripts/research/development_rates_report.py validate [--baseline baseline-s112]
    python3 scripts/research/development_rates_report.py league --baseline p2-after --leagues emlb vmlb ppl
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.evaluation import constants as K  # noqa: E402
from statsplusplus.evaluation import development as dev  # noqa: E402
from statsplusplus.models.development import DevObs, MeasureSpec, SeasonAgeRates, TypeRates  # noqa: E402

BASE = ROOT / "data" / "baselines"
# Spans of the Session 117 research (clean of league-wide re-grades); eMLB is reference only.
SPANS = {"vmlb": ("2033-09-16", "2034-11-04"), "ppl": ("1954-02-08", "1955-11-19"),
         "emlb": ("2033-11-09", "2034-07-03")}
CLOSURE_AGES = (17, 19, 21, 22, 23, 24, 25)
TOLERANCE = 1e-6


def _open(baseline: str, lg: str) -> tuple[sqlite3.Connection, str, list[float]]:
    fz = BASE / baseline / "frozen" / lg
    ctx = load_evaluation_context(fz)
    fit = (ctx.run_space or {})["tool_woba_fit"]
    return sqlite3.connect(f"file:{fz / 'league.db'}?mode=ro", uri=True), ctx.ratings_scale, fit


def _closure(t: Optional[TypeRates]) -> dict[int, Any]:
    return {c.start_age: c for c in t.closure} if t else {}


def _legacy(conn: sqlite3.Connection, kind: dr._Kind, scale: str, fit: list[float], lg: str) -> Optional[TypeRates]:
    return dr.measure_type(conn, kind, scale=scale, woba_fit=fit, spec=MeasureSpec.legacy(),
                           cycles=[SPANS[lg]], n_boot=0)


def cmd_gate(args: argparse.Namespace) -> int:
    ref = json.loads((BASE / "clean_leagues.json").read_text())
    ok = True
    for lg in ("vmlb", "ppl"):
        conn, scale, fit = _open(args.baseline, lg)
        hit, pit = _legacy(conn, dr.HITTER, scale, fit, lg), _legacy(conn, dr.PITCHER, scale, fit, lg)
        assert hit is not None and pit is not None
        worst = 0.0
        for a, r in hit.ages.items():
            R = ref[lg]["rates"][str(a)]
            assert r.n_obs == R["n"], (lg, a, r.n_obs, R["n"])
            diffs = [r.growth - R["grow"], r.revision - R["cut"], r.no_prog - R["no_prog"],
                     r.cut25 - R["cut25"], r.raise25 - R["raise25"]]
            diffs += [r.growth_q[k] - v for k, v in zip(("p25", "p50", "p75"), R["q"])]
            worst = max(worst, *(abs(d) for d in diffs))
        for name, t, ek, gk in (("hitters", hit, "eff_cuts", "eff_growth"), ("pitchers", pit, "pitch_eff_cuts", "pitch_eff_growth")):
            c = _closure(t)
            worst = max(worst, *(abs(c[a].with_cuts - ref[lg][ek][str(a)]) for a in c),
                        *(abs(c[a].growth_only - ref[lg][gk][str(a)]) for a in c))
        good = worst < TOLERANCE
        ok &= good
        print(f"{lg}: ages {min(hit.ages)}-{max(hit.ages)}, n per age matches, max abs diff {worst:.2e}  {'PASS' if good else 'FAIL'}")
    return 0 if ok else 1


def _fmt(v: Optional[float], nd: int = 2) -> str:
    return "-" if v is None else f"{v:.{nd}f}"


def _rng(c: Any, which: str) -> str:
    lo, hi = getattr(c, f"{which}_lo"), getattr(c, f"{which}_hi")
    return f"{getattr(c, which):.2f} [{_fmt(lo)}-{_fmt(hi)}]"


def _print_type(lg: str, label: str, old: Optional[TypeRates], new: TypeRates,
                variants: dict[str, TypeRates]) -> None:
    print(f"\n### {lg} {label}")
    print(f"status: **{new.status}**" + (f" ({new.status_reason})" if new.status_reason else "")
          + f"; cycle rule: **{new.cycle_rule}**; old method: one span {SPANS[lg][0]} -> {SPANS[lg][1]}"
          + (f"; NOTE {new.notes[0]}" if new.notes else ""))
    print("engine switches (league-wide, either type, pairs <= 90 days): " + ("none" if not new.switches else "; ".join(
        f"{s.start} -> {s.end} ({s.days} d) " + ", ".join(f"{k} {v:+.1f}" for k, v in s.shifts.items() if abs(v) >= 0.5)
        for s in new.switches)))
    print("\nCycles kept / excluded:\n")
    print("| Cycle | Status | Reason |")
    print("|---|---|---|")
    for c in new.cycles:
        print(f"| {c.start} → {c.end} | kept | {c.n_obs} observations, {c.n_released} released |")
    for e in new.excluded_cycles:
        print(f"| {e.start} → {e.end} | excluded | {e.reason} |")
    if new.status != "learned":
        return
    co, cn = _closure(old), _closure(new)
    print("\nEffective closure by 27, share of the gap (90% player-bootstrap range); old = research span:\n")
    print("| Start age | old cuts | old growth-only | revised cuts | revised growth-only |")
    print("|---|---|---|---|---|")
    for a in sorted(cn):
        print(f"| {a} | {_fmt(co[a].with_cuts if a in co else None)} | {_fmt(co[a].growth_only if a in co else None)} | "
              f"{_rng(cn[a], 'with_cuts')} | {_rng(cn[a], 'growth_only')} |")
    print("\nPer-cycle effective closure by 27 with cuts (kept cycles):\n")
    print("| Start age | " + " | ".join(f"{c.start[2:]}→{c.end[2:]}" for c in new.cycles) + " |")
    print("|---|" + "---|" * len(new.cycles))
    for a in sorted(cn):
        print(f"| {a} | " + " | ".join(_fmt(c.closure.get(a)) for c in new.cycles) + " |")
    ages = [a for a in (17, 19, 21, 23) if a in cn]
    print("\nDiagnostic variants, closure with cuts:\n")
    print("| Variant | " + " | ".join(f"age {a}" for a in ages) + " |")
    print("|---|" + "---|" * len(ages))
    for name, t in variants.items():
        c = _closure(t)
        print(f"| {name} | " + " | ".join(_fmt(c[a].with_cuts if a in c else None) for a in ages) + " |")
    sc = 1000 if label == "hitters" else 1
    print("\nPeak-age (27-28) regular median change per kept cycle (diagnostic, current/potential"
          f"{', wOBA x1000' if sc > 1 else ', points'}): "
          + "; ".join(f"{c.start[2:]}→{c.end[2:]} {c.peak_frame_current * sc:+.1f}/{c.peak_frame_potential * sc:+.1f} (n {c.n_peak_regulars})"
                      for c in new.cycles))
    print("\n| Age | n obs | released | growth/yr old | growth/yr revised [90%] | ceiling Δ/yr old | ceiling Δ/yr revised [90%] |")
    print("|---|---|---|---|---|---|---|")
    for a in sorted(new.ages):
        n, o = new.ages[a], old.ages.get(a) if old else None
        print(f"| {a} | {n.n_obs} | {n.n_released} ({n.n_released / n.n_obs:.0%}) | {_fmt(o.growth if o else None, 3)} | "
              f"{n.growth:+.3f} [{_fmt(n.growth_lo, 3)}, {_fmt(n.growth_hi, 3)}] | {_fmt(o.revision if o else None, 3)} | "
              f"{n.revision:+.3f} [{_fmt(n.revision_lo, 3)}, {_fmt(n.revision_hi, 3)}] |")
    nz = new.noise
    print(f"\nScouting noise: {len(nz.pairs)} near-zero pairs; edges {nz.edges}; growth correction "
          f"{[round(x, 4) for x in nz.growth_share]} of gap; n per band {list(nz.n_per_band)}; spread floor sd "
          f"growth {nz.growth_sd:.3f}, potential {nz.revision_sd:.3f}")
    print(f"\nReversal (window-2 potential change per year / starting gap; baseline {new.reversal_baseline:+.3f}):\n")
    print("| Window-1 potential change | n | window-1 share | window-2 potential/yr | window-2 growth/yr |")
    print("|---|---|---|---|---|")
    for r in new.reversal:
        print(f"| {r.band} | {r.n} | {r.window1_revision:+.2f} | {r.window2_revision:+.3f} | {r.window2_growth:+.3f} |")


def cmd_compare(args: argparse.Namespace) -> int:
    for lg in args.leagues:
        conn, scale, fit = _open(args.baseline, lg)
        tag = " (reference only: CCP boosts / re-rates)" if lg == "emlb" else ""
        print(f"\n## {lg}{tag}")
        pairs = dr.league_switch_pairs(conn, scale=scale, woba_fit=fit)
        for kind, label in ((dr.HITTER, "hitters"), (dr.PITCHER, "pitchers")):
            f = fit if kind is dr.HITTER else None

            def run(spec: Optional[MeasureSpec] = None, boot: int = 0) -> TypeRates:
                return dr.measure_type(conn, kind, scale=scale, woba_fit=f, spec=spec, n_boot=boot, switch_pairs=pairs)

            new = run(boot=args.n_boot)
            variants = {
                "revised (switch and long-gap cycles excluded, no frame)": new,
                "+ peak-age (27-28) frame subtracted": run(MeasureSpec(frame=True, frame_min_age=27, frame_max_age=28)),
                "+ all-regulars frame subtracted (retired)": run(MeasureSpec(frame=True)),
            }
            _print_type(lg, label, _legacy(conn, kind, scale, fit, lg), new, variants)
    return 0


# ---------------------------------------------------------------------------
# prior: pool vMLB + PPL seasons
# ---------------------------------------------------------------------------

PRIMARY = ("vmlb", "ppl")
KINDS = (("hitters", dr.HITTER), ("pitchers", dr.PITCHER))
PRIOR_BEGIN, PRIOR_END = "# BEGIN DEVELOPMENT_PRIOR (generated", "# END DEVELOPMENT_PRIOR"


class _Measured:
    """Observations and per-season rates of one league and player type, kept for the validation."""

    def __init__(self, baseline: str, lg: str, kind: dr._Kind) -> None:
        conn, scale, fit = _open(baseline, lg)
        pairs = dr.league_switch_pairs(conn, scale=scale, woba_fit=fit)
        self.spec = MeasureSpec()
        self.c = dr.collect(conn, kind, scale=scale, woba_fit=fit if kind is dr.HITTER else None, spec=self.spec,
                            switch_pairs=pairs)
        assert self.c.empty is None, f"{lg} {kind.name}: no usable cycle"
        self.seasons = sorted(set(self.c.seasons))
        self.by_season: dict[int, list[DevObs]] = {
            y: [x for x in self.c.obs if self.c.seasons[x.cycle] == y] for y in self.seasons}
        self.spans = {y: [self.c.cycles[i] for i, s in enumerate(self.c.seasons) if s == y] for y in self.seasons}

    def rates(self, obs: list[DevObs]) -> dict[int, SeasonAgeRates]:
        return dev.season_age_rates(obs, self.spec, self.c.noise)

    def season_rates(self, y: int) -> dict[int, SeasonAgeRates]:
        return self.rates(self.by_season[y])


def _fmt_q(q: dict[str, float]) -> str:
    return "{" + ", ".join(f'"{k}": {v:.4f}' for k, v in q.items()) + "}"


def _prior_literal(baseline: str, m: dict[tuple[str, str], _Measured]) -> tuple[str, dict[str, Any]]:
    out = ["# BEGIN DEVELOPMENT_PRIOR (generated by scripts/research/development_rates_report.py prior; do not edit by hand)",
           "DEVELOPMENT_PRIOR: dict[str, Any] = {", '    "version": 2,',
           '    "method": "Per-season trimmed-mean rates (top 1% of gainers per age dropped, scouting-noise corrected, '
           'released players stalled) of whole quiet-period cycles with no engine switch and no snapshot gap over 180 '
           'days, pooled with equal weight per season (a season is the unit of evidence); overlapping cycles that hold '
           'one season count once. Quantiles are the equal-weight mean of the seasons\' quantiles. Spread is the '
           'between-season sd pooled over the ages of each band and over leagues with two or more seasons.",',
           '    "sources": (']
    meta: dict[str, Any] = {}
    for lg in PRIMARY:
        hm = m[(lg, "hitters")]
        spans = {y: [f"{a} -> {b}" for a, b in hm.spans[y]] for y in hm.seasons}
        out.append(f'        {{"league": "{ {"vmlb": "vMLB", "ppl": "PPL"}[lg] }", "baseline": "{baseline}", '
                   f'"seasons": {tuple(hm.seasons)!r}, "cycles": {spans!r}}},')
        meta[lg] = spans
    out.append("    ),")
    out.append('    "source_settings": None,   # the source leagues\' OOTP development settings are unknown')
    def ages_block(pooled: dict[int, Any], indent: str) -> list[str]:
        rows = []
        for a, r in pooled.items():
            rows.append(f'{indent}{a}: {{"growth": {r.growth:.4f}, "revision": {r.revision:.4f}, "n_seasons": {r.n_seasons}, '
                        f'"n_obs": {r.n_obs}, "n_players": {r.n_players},')
            rows.append(f'{indent}    "growth_q": {_fmt_q(r.growth_q)},')
            rows.append(f'{indent}    "revision_q": {_fmt_q(r.revision_q)}}},')
        return rows

    def season_list(key: str, leagues: tuple[str, ...]) -> list[dict[int, SeasonAgeRates]]:
        return [m[(lg, key)].season_rates(y) for lg in leagues for y in m[(lg, key)].seasons]

    for key, _ in KINDS:
        pooled = dev.pool_seasons(season_list(key, PRIMARY))
        spread = dev.between_season_spread(
            [[m[(lg, key)].season_rates(y) for y in m[(lg, key)].seasons] for lg in PRIMARY], K.DEVELOPMENT_AGE_BANDS)
        out.append(f'    "{key}": {{')
        out.append('        "ages": {')
        out += ages_block(pooled, "            ")
        out.append("        },")
        out.append('        "spread": {')
        for sp in spread:
            out.append(f'            "{sp.band}": {{"growth_sd": {sp.growth_sd:.4f}, "revision_sd": {sp.revision_sd:.4f}, "dof": {sp.dof}}},')
        out.append("        },")
        out.append("    },")
    out.append('    # A source league blends against the prior built without its own seasons (leave-one-out).')
    out.append('    "leave_one_out": {')
    for lg in PRIMARY:
        name = {"vmlb": "vMLB", "ppl": "PPL"}[lg]
        others = tuple(x for x in PRIMARY if x != lg)
        out.append(f'        "{name}": {{')
        for key, _ in KINDS:
            out.append(f'            "{key}": {{"ages": {{')
            out += ages_block(dev.pool_seasons(season_list(key, others)), "                ")
            out.append("            }},")
        out.append("        },")
    out.append("    },")
    out.append("}")
    out.append("# END DEVELOPMENT_PRIOR")
    return "\n".join(out), meta


def cmd_prior(args: argparse.Namespace) -> int:
    m = {(lg, key): _Measured(args.baseline, lg, kind) for lg in PRIMARY for key, kind in KINDS}
    text, meta = _prior_literal(args.baseline, m)
    if not args.write:
        print(text)
        return 0
    path = ROOT / "src" / "statsplusplus" / "evaluation" / "constants.py"
    src = path.read_text()
    if PRIOR_BEGIN in src:
        a, b = src.index(PRIOR_BEGIN), src.index(PRIOR_END) + len(PRIOR_END)
    else:      # first write: replace the placeholder line
        a = src.index("DEVELOPMENT_PRIOR: dict[str, Any] = {")
        b = src.index("\n", a)
    path.write_text(src[:a] + text + src[b:])
    print(f"wrote {path}")
    return 0


# ---------------------------------------------------------------------------
# validate: V1 time holdout, V2 league holdout
# ---------------------------------------------------------------------------

def _blend(prior_seasons: list[dict[int, SeasonAgeRates]], league: list[dict[int, SeasonAgeRates]]):
    ages, w = dev.blend_league(dev.pool_seasons(prior_seasons), league, K.DEVELOPMENT_BLEND_S0, K.DEVELOPMENT_MIN_PLAYERS)
    return ages, w


def _cov_rows(label: str, cov: dict[str, dict[str, Any]], tol: float, spread: dict[str, Any]) -> list[str]:
    lines = []
    for band, r in cov.items():
        def c(metric: str) -> str:
            cells = []
            for name, nominal in dev.COVERAGE_LEVELS:
                lo, hi = r[f"{metric}_{name}"]
                miss = dev.interval_miss(lo, hi, nominal) > tol / 100
                cells.append((f"{lo * 100:.0f}" if hi - lo < 0.02 else f"{lo * 100:.0f}-{hi * 100:.0f}") + ("*" if miss else ""))
            return " ".join(f"{c:>6}" for c in cells)
        sd = spread.get(band)
        z = ""
        if sd and sd.growth_sd > 0 and r["growth_mean_diff"] is not None:
            z = f"{r['growth_mean_diff'] / sd.growth_sd:+.1f}sd"
        gd = r["growth_mean_diff"]
        lines.append(f"  {label:34} {band:6} n={r['n']:5}  growth P10/50/90 {c('growth')}  revision {c('revision')}  "
                     f"mean diff {'-' if gd is None else f'{gd:+.3f}'} {z}")
    return lines


def _cells(r: dict[str, Any], tol: float) -> tuple[int, list[str]]:
    """How many of the six coverage cells (growth / revision x P10 / P50 / P90) meet the tolerance, and the misses."""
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
    spec = MeasureSpec()
    bands = K.DEVELOPMENT_AGE_BANDS
    detail: list[str] = []
    summary: list[tuple[str, str, str, float, dict[str, dict[str, Any]], dict[str, Any]]] = []
    for key, kind in KINDS:
        m = {lg: _Measured(args.baseline, lg, kind) for lg in PRIMARY}
        spread = {sp.band: sp for sp in dev.between_season_spread(
            [[m[lg].season_rates(y) for y in m[lg].seasons] for lg in PRIMARY], bands)}
        v, p = m["vmlb"], m["ppl"]

        def add(check: str, label: str, tol: float, cov: dict[str, dict[str, Any]]) -> None:
            summary.append((key, check, label, tol, cov, spread))
            detail.extend(_cov_rows(f"{key[:3]} {label}", cov, tol, spread))

        for tr, te in ((1954, 1955), (1955, 1954)):                       # V1: PPL season to the other season
            train = p.season_rates(tr)
            others = [v.season_rates(y) for y in v.seasons]
            bl, w = _blend(others, [train])         # leave-one-out: the prior is built without this league's seasons
            for name, rates in ((f"PPL {tr}->{te} own season only", dev.pool_seasons([train])),
                                (f"PPL {tr}->{te} blend (w={w:.2f})", bl)):
                add("V1", name, 5, dev.quantile_coverage(p.by_season[te], rates, bands, spec))
        for tr_par in (0, 1):                                              # V1: vMLB has one season: split by player id
            tr_obs = [x for x in v.by_season[v.seasons[0]] if x.pid % 2 == tr_par]
            te_obs = [x for x in v.by_season[v.seasons[0]] if x.pid % 2 != tr_par]
            train = v.rates(tr_obs)
            bl, w = _blend([p.season_rates(y) for y in p.seasons], [train])   # prior without vMLB
            for name, rates in ((f"vMLB split {tr_par}->{1 - tr_par} own half only", dev.pool_seasons([train])),
                                (f"vMLB split {tr_par}->{1 - tr_par} blend (w={w:.2f})", bl)):
                add("V1", name, 5, dev.quantile_coverage(te_obs, rates, bands, spec))
        for src, dst in (("vmlb", "ppl"), ("ppl", "vmlb")):               # V2: one league's prior predicts the other
            pri = dev.pool_seasons([m[src].season_rates(y) for y in m[src].seasons])
            for y in m[dst].seasons:
                add("V2", f"{src} prior -> {dst} {y}", 10, dev.quantile_coverage(m[dst].by_season[y], pri, bands, spec))
    print("Coverage cells = growth / revision x P10 / P50 / P90 of the predicted per-age quantiles; a cell passes when its nominal")
    print("level (10 / 50 / 90%) lies within the tolerance of the realized coverage range (V1 +-5 points, V2 +-10; a range arises")
    print("when the quantile sits in the 'no change' mass). Mean z = (predicted - realized mean growth) / between-season sd of the band")
    print("(1.96 = the 95% interval; PPL's one season pair is the only spread estimate, so z is not independent evidence).\n")
    print(f"{'type':9} {'check':3} {'prediction':42} {'tol':>3}  " + "  ".join(f"{b:>10}" for b in [f'{lo}-{hi}' for lo, hi in bands] + ['all']) + "   max|z|")
    for key, check, label, tol, cov, spread in summary:
        cells = []
        zs = []
        for b in [f"{lo}-{hi}" for lo, hi in bands] + ["all"]:
            if b not in cov:
                cells.append(f"{'-':>10}")
                continue
            ok, misses = _cells(cov[b], tol)
            cells.append(f"{ok}/6 {','.join(misses)[:12]:<8}".rjust(10)[:10] if misses else f"{ok}/6".rjust(10))
            sd = spread.get(b)
            gd = cov[b]["growth_mean_diff"]
            if b != "all" and sd and sd.growth_sd > 0 and gd is not None:
                zs.append(abs(gd / sd.growth_sd))
        print(f"{key:9} {check:3} {label:42} {tol:>3}  " + "  ".join(cells) + f"   {max(zs):.1f}" if zs else
              f"{key:9} {check:3} {label:42} {tol:>3}  " + "  ".join(cells))
    if args.detail:
        print("\nDetail (coverage ranges; * = miss):")
        print("\n".join(detail))
    return 0


# ---------------------------------------------------------------------------
# league: the blended rates a league runs on
# ---------------------------------------------------------------------------

def cmd_league(args: argparse.Namespace) -> int:
    for lg in args.leagues:
        snap = BASE / args.baseline / f"{lg}_development_rates.json"       # an eval_baseline snapshot's output
        raw = json.loads(snap.read_text()) if snap.exists() else load_evaluation_context(BASE / args.baseline / "frozen" / lg).development_rates
        print(f"\n## {lg}  (stored rates version {(raw or {}).get('rates_version')})")
        for kind in ("hitter", "pitcher"):
            r = dev.league_rates(raw, kind, K.DEVELOPMENT_PRIOR, s0=K.DEVELOPMENT_BLEND_S0,
                                 min_players=K.DEVELOPMENT_MIN_PLAYERS, break_sds=K.DEVELOPMENT_BREAK_SDS)
            print(f"{kind}s: {r.status}, S={r.seasons}, w={r.w:.2f}, prior v{r.prior_version}")
            print("  age  " + "  ".join(f"{a:>5}" for a in r.ages))
            print("  grow " + "  ".join(f"{b.growth:5.3f}" for b in r.ages.values()))
            print("  cut  " + "  ".join(f"{b.revision:5.3f}" for b in r.ages.values()))
            print("  from " + "  ".join(f"{b.source:>5}" for b in r.ages.values()))
            for note in r.notes + r.flags:
                print("  note:", note)
            if r.notes and "source league" in r.notes[0]:
                old = dev.league_rates(raw, kind, K.DEVELOPMENT_PRIOR, s0=K.DEVELOPMENT_BLEND_S0,
                                       min_players=K.DEVELOPMENT_MIN_PLAYERS, break_sds=K.DEVELOPMENT_BREAK_SDS,
                                       leave_one_out=False)
                def clo(x: Any) -> dict[int, float]:
                    g, c = {a: b.growth for a, b in x.ages.items()}, {a: b.revision for a, b in x.ages.items()}
                    return {s: dev.effective_closure(g, c, s, 26, True) for s in (17, 19, 21, 23)}
                a, b = clo(old), clo(r)
                print("  vs full prior (before LOO): closure by 27 at 17/19/21/23 "
                      + " ".join(f"{a[s]:.2f}->{b[s]:.2f}" for s in a)
                      + "; growth shift ages 17-26 (max abs) "
                      + f"{max(abs(r.ages[x].growth - old.ages[x].growth) for x in r.ages):.3f}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("gate", "compare", "prior", "validate", "league"):
        s = sub.add_parser(name)
        s.add_argument("--baseline", default="baseline-s112")
        if name in ("compare", "league"):
            s.add_argument("--leagues", nargs="+", default=["vmlb", "ppl", "emlb"])
        if name == "compare":
            s.add_argument("--n-boot", type=int, default=200)
        if name == "prior":
            s.add_argument("--write", action="store_true")
        if name == "validate":
            s.add_argument("--detail", action="store_true")
    args = p.parse_args()
    return {"gate": cmd_gate, "compare": cmd_compare, "prior": cmd_prior, "validate": cmd_validate,
            "league": cmd_league}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
