#!/usr/bin/env python3
"""Rate or usage? The residual over-projection of established hitters by playing-time tier and age (finalization Phase 4; report only).

Per league, for the as-of MLB hitters with a projection, in two populations (the scorecard's established hitters, and every
MLB-level hitter with zero and low-usage seasons included), grouped by ex-ante tier (PA in the season before the scored one:
450+, 250-449, under 250) and age. The talent projection is the stored path's ``war_rate`` (full-season WAR at the priced
usage ``basis`` PA, the anchor hitters' mean PA in the league's ``USAGE_FACTOR``); ``actual`` is the scored season's WAR (0 for a
player with no line; eMLB's partial season is divided by the share of the season played, PA and WAR alike). The gap
``actual - war_rate`` splits exactly into

    rate part   (actual rate - priced rate) x PA realized / 600     (rate = group WAR per 600 PA; priced rate = sum war_rate / sum basis x 600)
    usage part  priced rate x (PA realized - basis) / 600

so the rate part is what the tools-to-WAR level explains and the usage part is what playing time explains. Nothing is changed.

    python3 scripts/research/hitter_tier_diagnostic.py --run new8 --out data/baselines/scorecard/hitter_tier_diagnostic.md
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard_score as ss  # noqa: E402
import scorecard_usage_gate as ug  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402

TIERS = (("450+", 450.0, 1e9), ("250-449", 250.0, 450.0), ("<250", -1.0, 250.0))
AGES = ((0, 25, "<=25"), (26, 28, "26-28"), (29, 31, "29-31"), (32, 99, "32+"))


def _rows(L: Any, run: str, lg: str, frac: float) -> tuple[list[dict[str, Any]], float]:
    ctx = load_evaluation_context(ss.SC / run / "root" / "data" / lg)
    basis = float(((ctx.weights.get("USAGE_FACTOR") or {}).get("H") or {}).get("basis") or 540.0)
    c = ss.eng_db("new", lg)
    est = {r["pid"] for r in ss.established_rows(L) if r["role"] == "H"}
    out = []
    scaled = L.cfg["scaled"]
    for pid, e in L.ev["new"].items():
        if e["level"] != "MLB" or e["bucket"] in ("SP", "RP") or pid not in L.proj["new"]:
            continue
        yr = next((y for y in ss.store.get_path(c, pid) if y.season == L.cfg["out_year"]), None)
        if yr is None:
            continue
        ln = L.o_lines["bat"].get(pid, {}).get(L.cfg["out_year"])
        pa = float(ln["pa"]) if ln else 0.0
        war = float(ln["war"]) if ln else 0.0
        if scaled and frac > 0:
            pa, war = pa / frac, war / frac
        prior = (L.a_lines["bat"].get(pid, {}).get(L.cfg["out_year"] - 1) or {}).get("pa", 0.0)
        out.append({"pid": pid, "age": int(e["age"] or 0), "tier": next(n for n, lo, hi in TIERS if lo <= prior < hi),
                    "pa": pa, "war": war, "rate_talent": float(yr.war_rate), "proj": float(yr.war), "est": pid in est})
    c.close()
    return out, basis


def _line(label: str, g: list[dict[str, Any]], basis: float) -> str:
    n = len(g)
    mp = sum(r["pa"] for r in g) / n
    act = sum(r["war"] for r in g) / n
    tal = sum(r["rate_talent"] for r in g) / n
    proj = sum(r["proj"] for r in g) / n
    ra = sum(r["war"] for r in g) / max(sum(r["pa"] for r in g), 1e-9) * 600
    rp = sum(r["rate_talent"] for r in g) / (basis * n) * 600
    rate_part = (ra - rp) * mp / 600
    use_part = rp * (mp - basis) / 600
    return (f"| {label} | {n} | {act:.2f} | {tal:.2f} | {proj:.2f} | {act - tal:+.2f} | {rate_part:+.2f} | {use_part:+.2f} | "
            f"{mp:.0f} ({mp / basis:.2f}) | {ra:.2f} | {rp:.2f} |")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="new8")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ss.NEW = a.run
    head = ["| group | n | actual | talent (war_rate) | path proj | actual - talent | rate part | usage part | PA (share of basis) | rate actual /600 | rate priced /600 |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    out = [f"# Residual hitter over-projection: rate or usage? ({a.run})\n",
           "Rate part + usage part = actual - talent. Zero-season section: every MLB-level hitter with a projection, no line = 0 PA / 0 WAR.\n"]
    tot: dict[str, list[tuple[float, float]]] = {}
    for lg in ("vmlb", "emlb", "ppl"):
        L = ss.League(lg)
        frac = ug._season_fraction(L)
        rows, basis = _rows(L, a.run, lg, frac)
        out.append(f"\n## {lg} (priced basis {basis:.0f} PA; season share {frac:.2f})\n")
        for title, pop in (("Existing section (established hitters)", [r for r in rows if r["est"]]),
                           ("Zero-season section (every MLB-level hitter)", rows)):
            out += [f"\n**{title}**\n", *head, _line("all", pop, basis)]
            for tier, lo, hi in TIERS:
                g = [r for r in pop if r["tier"] == tier]
                if len(g) >= 8:
                    out.append(_line(f"tier {tier}", g, basis))
                for alo, ahi, an in AGES:
                    gg = [r for r in g if alo <= r["age"] <= ahi]
                    if len(gg) >= 12:
                        out.append(_line(f"tier {tier}, age {an}", gg, basis))
            g_all = pop
            ra = sum(r["war"] for r in g_all) / max(sum(r["pa"] for r in g_all), 1e-9) * 600
            rp = sum(r["rate_talent"] for r in g_all) / (basis * len(g_all)) * 600
            mp = sum(r["pa"] for r in g_all) / len(g_all)
            tot.setdefault(title.split(" (")[0], []).append(((ra - rp) * mp / 600, rp * (mp - basis) / 600))
    out.append("\n## Mapping check: the anchor season against the scored season (hitters with PA >= 300 in the anchor season)\n")
    out.append("The runs-to-WAR anchor is fitted on the league's latest complete season at calibrate time (state year - 1) over PA >= 300 hitters. "
               "`tool_war` is the as-of tools-only WAR at the priced usage (basis PA); rate = WAR per 600 PA. "
               "Anchor season: realized rate vs the as-of tool rate of the same hitters (in sample). Scored season: the same hitters with PA >= 130.\n")
    out.append("| league | anchor season | n | actual rate | tool rate | gap | scored season | n | actual rate | tool rate | gap | league WAR per 600 PA, PA >= 300, by season |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for lg in ("vmlb", "emlb", "ppl"):
        L = ss.League(lg)
        ctx = load_evaluation_context(ss.SC / a.run / "root" / "data" / lg)
        basis = float(((ctx.weights.get("USAGE_FACTOR") or {}).get("H") or {}).get("basis") or 540.0)
        ay = L.state_year - 1
        sy = L.cfg["out_year"]
        def pop(lines: dict, year: int, minpa: float) -> list[tuple[float, float, float]]:
            r = []
            for pid, e in L.ev["new"].items():
                if e["level"] != "MLB" or e["bucket"] in ("SP", "RP"):
                    continue
                ln = (lines.get(pid) or {}).get(year)
                if ln and ln["pa"] >= minpa:
                    r.append((ln["war"], ln["pa"], float(e["tool_war"] or 0)))
            return r
        pa_, ps_ = pop(L.a_lines["bat"], ay, 300.0), pop(L.o_lines["bat"], sy, 130.0)
        def rates(g: list[tuple[float, float, float]]) -> tuple[float, float, float]:
            ra = sum(w for w, _, _ in g) / sum(p for _, p, _ in g) * 600
            rt = sum(t for _, _, t in g) / (basis * len(g)) * 600
            return ra, rt, ra - rt
        ra1, rt1, g1 = rates(pa_)
        ra2, rt2, g2 = rates(ps_)
        series = []
        for y in sorted({y for v in L.o_lines["bat"].values() for y in v}):
            q = [(v[y]["war"], v[y]["pa"]) for v in L.o_lines["bat"].values() if y in v and v[y]["pa"] >= 300]
            if len(q) >= 50:
                series.append(f"{y}: {sum(w for w, _ in q) / sum(p for _, p in q) * 600:.2f}")
        out.append(f"| {lg} | {ay} | {len(pa_)} | {ra1:.2f} | {rt1:.2f} | {g1:+.2f} | {sy} | {len(ps_)} | {ra2:.2f} | {rt2:.2f} | {g2:+.2f} | {'; '.join(series[-8:])} |")
    out.append("\n## Summary: share of the gap (all hitters of the section, by league)\n")
    out.append("| section | league | rate part | usage part |\n|---|---|---|---|")
    for title, vals in tot.items():
        for lg, (rp_, up_) in zip(("vmlb", "emlb", "ppl"), vals):
            out.append(f"| {title} | {lg} | {rp_:+.2f} | {up_:+.2f} |")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
