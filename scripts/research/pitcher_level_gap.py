"""Pitcher evaluation step 7 review (A): is the spine's shortfall for veterans selection or bias? Research only, read-only.

Per league and role, mean (actual WAR - spine WAR) by MLB stat-confidence band (career IP through the season):

    fit      the season the ratings belong to, spine fitted on every season (in-sample)
    next     the next season, spine fitted without it (held out), predicted from the previous season's ratings

A gap that is large in-sample but shrinks held out is selection (pitchers who stick around ran above their ratings that
season). A gap that stays held out is bias. For the veterans (stat confidence >= .9) the held-out gap is then recomputed
with one part of the spine swapped at a time:

    linear      no saturation (the top / bottom bend removed)
    actual IP   the target season's actual innings instead of the role-mean volume (oracle volume, a diagnostic)
    count int   intercept reproducing the count-weighted, not IP-weighted, mean WAR per 9
    BF >= 300   spine fitted on pitcher-seasons with at least 300 batters faced (default 100)

``--quality-ip`` adds the report-only P5 test (step 7 review A): innings = role mean + stamina slope + a quality slope
(IP per standard deviation of the spine's WAR per 9 within the role), fitted per league and role on the training seasons
and shrunk toward the Phase A prior (``QIP_PRIOR`` IP per SD) by n / (n + ``QIP_K``). Pass rule, decided before running:
it narrows |held-out gap| of the veterans in vMLB and PPL for both roles and flips no sign.

    python3 scripts/research/pitcher_level_gap.py [--data golden-pe9n]
"""
from __future__ import annotations

import argparse
import dataclasses
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any, Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from pitcher_step7_holdout import mlb_war  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data.pitcher_spine_data import load_pitcher_seasons  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as pr  # noqa: E402
from statsplusplus.evaluation.constants import PITCHER_RP_MIN_IP  # noqa: E402
from statsplusplus.evaluation.player_value import stat_confidence  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
SC_BANDS = ((0.0, 0.5), (0.5, 0.9), (0.9, 1.01))
LIMIT = {True: 0.10, False: 0.05}
QIP_PRIOR = 9.0        # Phase A section 2.3: quality adds about 6-12 IP per standard deviation; the midpoint
QIP_K = 100.0          # pitcher-seasons: a role with 100 in the training seasons weighs its own slope half


def _quality_slope(space: pr.PitcherRunSpace, train: list[Any], sp: bool) -> tuple[float, float, float, float, int]:
    """(shrunk slope, own slope, mean, sd of WAR per 9) of residual innings on standardized spine WAR per 9, for one role."""
    rows = [s for s in train if s.sp == sp and s.ip >= PITCHER_RP_MIN_IP]
    w9 = [pr.war9(space, pr.tools_of(s), sp) for s in rows]
    m, sd = st.mean(w9), st.pstdev(w9) or 1.0
    x = [(v - m) / sd for v in w9]
    y = [s.ip - pr.expected_ip(space, sp, s.stamina) for s in rows]
    mx, my = st.mean(x), st.mean(y)
    own = sum((a - mx) * (b - my) for a, b in zip(x, y)) / max(1e-9, sum((a - mx) ** 2 for a in x))
    w = len(rows) / (len(rows) + QIP_K)
    return w * own + (1 - w) * QIP_PRIOR, own, m, sd, len(rows)


SLOPES: list[str] = []


def _fit(seasons: list[Any], sd: Any, min_bf: Optional[int] = None) -> Optional[pr.PitcherRunSpace]:
    if min_bf is None:
        return pr.fit_pitcher_run_space(seasons, movement_tool=sd.movement_tool, has_pbabip=sd.has_pbabip)
    old = pr.PITCHER_MIN_BF
    try:
        pr.PITCHER_MIN_BF = min_bf          # type: ignore[misc]
        return pr.fit_pitcher_run_space(seasons, movement_tool=sd.movement_tool, has_pbabip=sd.has_pbabip)
    finally:
        pr.PITCHER_MIN_BF = old             # type: ignore[misc]


def _count_intercept(space: pr.PitcherRunSpace, seasons: list[Any]) -> pr.PitcherRunSpace:
    """The same spine with the intercept set so the count-weighted mean WAR per 9 of the fitted pitchers is reproduced."""
    q = [s for v in pr.usable(seasons).values() for s in v if s.ip >= PITCHER_RP_MIN_IP]
    mean_war9 = st.mean(9.0 * s.war / s.ip for s in q)
    mean_pred = st.mean(pr.war9(space, pr.tools_of(s), s.sp) for s in q)
    return dataclasses.replace(space, intercept=space.intercept + mean_war9 - mean_pred)


def run(lg: str, data: str) -> None:
    d = eb.BASE / data / lg
    ctx = load_evaluation_context(d)
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    sd = load_pitcher_seasons(conn, ctx.ratings_scale)
    conn.row_factory = None
    assert sd is not None
    war, ip = mlb_war(conn)
    conn.close()
    seasons = sorted({s.season for s in sd.seasons})
    full = _fit(sd.seasons, sd)
    assert full is not None

    def sc_of(s: Any, through: int) -> float:
        return stat_confidence(0, sum(v for y, v in ip[s.pid].items() if y <= through))

    fit_rows = [(s.sp, sc_of(s, s.season), s.war - pr.peak_war(full, pr.tools_of(s), s.sp, s.stamina), s.ip)
                for s in sd.seasons if s.ip >= PITCHER_RP_MIN_IP]
    held: list[tuple[bool, float, dict[str, float], float]] = []
    for t in seasons:
        if t - 1 not in seasons:
            continue
        rest = [s for s in sd.seasons if s.season != t]
        variants: dict[str, Optional[pr.PitcherRunSpace]] = {"spine": _fit(rest, sd), "BF >= 300": _fit(rest, sd, 300)}
        base = variants["spine"]
        if base is None:
            continue
        variants["count int"] = _count_intercept(base, rest)
        qs = {sp_: _quality_slope(base, rest, sp_) for sp_ in (True, False)}
        for sp_, (sl, own, _, _, n) in qs.items():
            SLOPES.append(f"| {lg} | {t} | {'SP' if sp_ else 'RP'} | {n} | {own:+.1f} | {sl:+.1f} |")
        for s in (x for x in sd.seasons if x.season == t - 1):
            act_ip = ip[s.pid].get(t, 0.0)
            if act_ip < PITCHER_RP_MIN_IP:
                continue
            y = war[s.pid][t]
            tools = pr.tools_of(s)
            preds: dict[str, float] = {}
            for name, sp_ in variants.items():
                if sp_ is not None:
                    preds[name] = pr.peak_war(sp_, tools, s.sp, s.stamina)
            preds["linear"] = pr.linear_war(base, tools, s.sp, s.stamina)
            preds["actual IP"] = pr.saturate_war(pr.war9(base, tools, s.sp) * act_ip / 9.0, pr.anchor_of(base, s.sp))
            sl, _, m9, sd9, _ = qs[s.sp]
            w9 = pr.war9(base, tools, s.sp)
            q_ip = max(0.0, pr.expected_ip(base, s.sp, s.stamina) + sl * (w9 - m9) / sd9)
            preds["quality IP"] = pr.saturate_war(w9 * q_ip / 9.0, pr.anchor_of(base, s.sp))
            held.append((s.sp, sc_of(s, t - 1), {k: y - v for k, v in preds.items()}, act_ip))

    for sp in (True, False):
        role = "SP" if sp else "RP"
        cells = []
        for lo, hi in SC_BANDS:
            f = [g for r, c, g, _ in fit_rows if r == sp and lo <= c < hi]
            h = [g["spine"] for r, c, g, _ in held if r == sp and lo <= c < hi]
            cells.append(f"{st.mean(f):+.2f} ({len(f)}) / {st.mean(h):+.2f} ({len(h)})" if f and h else
                         f"{st.mean(f) if f else float('nan'):+.2f} ({len(f)}) / - ({len(h)})")
        print(f"| {lg} | {role} | " + " | ".join(cells) + " |")
        vet = [g for r, c, g, _ in held if r == sp and c >= 0.9]
        if vet:
            QIP.append((lg, role, len(vet), st.mean(g["spine"] for g in vet), st.mean(g["quality IP"] for g in vet)))
            gap = st.mean(g["spine"] for g in vet)
            if abs(gap) > LIMIT[sp]:
                swaps = " | ".join(f"{k} {st.mean(g[k] for g in vet if k in g):+.2f}"
                                   for k in ("linear", "actual IP", "count int", "BF >= 300"))
                VET.append(f"| {lg} | {role} | {len(vet)} | {gap:+.2f} | {swaps} |")
            else:
                VET.append(f"| {lg} | {role} | {len(vet)} | {gap:+.2f} (within {LIMIT[sp]:.2f}) | - | - | - | - |")


VET: list[str] = []
QIP: list[tuple[str, str, int, float, float]] = []


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--data", default="golden-pe9n")
    a = p.parse_args()
    print("## Mean (actual - spine) WAR by stat-confidence band: fitting season (in-sample) / next season (held out)\n")
    print("Pitcher-seasons with at least 20 IP in the season scored. (n)\n")
    print("| league | role | " + " | ".join(f"sc {lo:g}-{min(hi, 1):g}: fit / next" for lo, hi in SC_BANDS) + " |")
    print("|---|---|" + "---|" * len(SC_BANDS))
    for lg in LEAGUES:
        run(lg, a.data)
    print("\n## Veterans (sc >= .9), held-out gap with one spine part swapped (limit SP 0.10, RP 0.05)\n")
    print("| league | role | n | held-out gap | linear (no saturation) | actual IP | count-weighted intercept | BF >= 300 |")
    print("|---|---|---|---|---|---|---|---|")
    print("\n".join(VET))
    print(f"\n## P5 test: quality-dependent innings (report only; prior {QIP_PRIOR:g} IP per SD, k {QIP_K:g})\n")
    print("Slope of residual innings (actual - role mean - stamina slope) on standardized spine WAR per 9, training seasons:\n")
    print("| league | target season | role | n | own slope (IP per SD) | shrunk slope |")
    print("|---|---|---|---|---|---|")
    print("\n".join(SLOPES))
    print("\nVeterans' held-out gap without / with the quality slope; pass = narrower |gap| in vMLB and PPL for both roles, "
          "no sign flipped:\n")
    print("| league | role | n | held-out gap without | with quality IP | narrower | sign kept |")
    print("|---|---|---|---|---|---|---|")
    ok = True
    for lg, role, n, g0, g1 in QIP:
        nar, keep = abs(g1) < abs(g0), (g0 > 0) == (g1 > 0) or g1 == 0
        ok = ok and nar and keep
        print(f"| {lg} | {role} | {n} | {g0:+.3f} | {g1:+.3f} | {'yes' if nar else 'no'} | {'yes' if keep else 'no'} |")
    print(f"\nPass rule: {'PASS' if ok and QIP else 'FAIL'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
