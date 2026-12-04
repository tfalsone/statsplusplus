#!/usr/bin/env python3
"""Pitcher run spine report (pitcher-evaluation step 1): the calibrated spine, V-S1, V-S2 and the tails table.

Runs the PRODUCTION calibration code (``data.pitcher_spine_data`` + ``evaluation.pitcher_runs``) on the frozen leagues of
a baseline, read-only, and prints markdown tables:

    fit      the spine per league: retained terms with se / t and per-season slopes, league constants, rho, beta, delta,
             IP volume, saturation anchors, notes
    vs1      V-S1: held-out WAR per 9 IP R2 of the full spine vs a direct linear fit on the same ratings plus role
             (same league other seasons, and the other league), slopes only (the test season's mean is re-centred)
    vs2      V-S2: no-clamp check on MiLB pitcher-seasons by rating band (realized vs spine-predicted run value, within
             stats league)
    tails    prospects' floor WAR below the bottom anchor, hitters and pitchers side by side
    all      everything

    python3 scripts/research/pitcher_spine_report.py [fit|vs1|vs2|tails|all] [--baseline baseline-s112]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

import pitcher_common as pc
from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.config.ratings import norm_continuous
from statsplusplus.data.pitcher_spine_data import SpineData, load_pitcher_seasons
from statsplusplus.evaluation import pitcher_runs as pr
from statsplusplus.evaluation.facet_runs import composite_to_runs, runs_to_war, saturate_war
from statsplusplus.models.pitcher_runs import PitcherRunSpace, PitcherSeason

PRIMARY = ("vmlb", "ppl")
MIN_IP = 40.0                      # held-out scoring sample, as in Phase A


def load(lg: str, baseline: str) -> tuple[SpineData, PitcherRunSpace]:
    conn = pc.conn_for(lg, baseline)
    d = load_pitcher_seasons(conn, pc.scale_for(lg, baseline))
    assert d is not None, lg
    space = pr.fit_pitcher_run_space(d.seasons, movement_tool=d.movement_tool, has_pbabip=d.has_pbabip)
    assert space is not None, lg
    conn.close()
    return d, space


def _sub(rows: Sequence[PitcherSeason], seasons: Sequence[int]) -> list[PitcherSeason]:
    return [s for s in rows if s.season in seasons]


# ---------------------------------------------------------------------------
def table_fit(baseline: str) -> None:
    print("\n## Calibrated pitcher_run_space per league")
    for lg in pc.LEAGUES:
        d, sp = load(lg, baseline)
        print(f"\n### {lg}: movement tool {sp.movement_tool}, PBABIP {'yes' if sp.has_pbabip else 'no'}, seasons {list(sp.seasons)} "
              f"(snapshots {d.snapshots}), {sp.n_seasons_pitchers} pitcher-seasons")
        print("| rate | n | R2 | intercept | retained terms: coef per rating point (se, t; per-season slopes) | dropped |")
        print("|---|---|---|---|---|---|")
        for t, f in sp.rates.items():
            terms = "; ".join(f"{x.feature} {x.coef:+.5f} ({x.se:.5f}, t {x.t:+.1f}; " + ", ".join(f"{c:+.5f}" for c in x.season_coefs) + ")"
                              for x in f.terms) or "none"
            print(f"| {t} | {f.n} | {f.r2:.3f} | {f.intercept:+.4f} | {terms} | {', '.join(f.dropped) or '—'} |")
        print(f"\nHBP/BF {sp.hbp_rate:.4f}, x9 (BF/IP) {sp.bf_per_ip:.2f}, q (BIP/IP) {sp.bip_per_ip:.2f}, league BABIP {sp.babip_lg:.3f}, "
              f"rho {sp.rho:.3f} (se {sp.rho_se:.3f}), xruns mean {sp.xruns_mean:.3f}, beta {sp.beta:.4f} (se {sp.beta_se:.4f}), "
              f"delta_SP {sp.delta_sp:.4f} (se {sp.delta_sp_se:.4f}), intercept {sp.intercept:+.4f}")
        print("\n| role | mean IP | IP per stamina point (se) | mean stamina | n |")
        print("|---|---|---|---|---|")
        for role in ("SP", "RP"):
            i = sp.ip[role]
            print(f"| {role} | {i.mean_ip:.0f} | {i.stamina_slope:+.2f} ({i.stamina_slope_se:.2f}) | {i.mean_stamina:.0f} | {i.n} |")
        rg = lambda r: "—" if r is None else f"{r[0]:+.2f} .. {r[1]:+.2f}"          # noqa: E731
        print("\nSaturation anchors (bootstrap 5-95 % in brackets); shrunk bottom = w x league + (1 - w) x pooled, w = n / (n + k):")
        print("| role | n | source | sat_bot (league) | sat_bot shrunk | w | pooled | sat_mid | sat_top |")
        print("|---|---|---|---|---|---|---|---|---|")
        for role in ("SP", "RP"):
            a = sp.sat[role]
            print(f"| {role} | {a.n} | {a.source} | {a.sat_bot:+.2f} [{rg(a.bot_range)}] | {a.sat_bot_shrunk:+.2f} | {a.sat_bot_w:.2f} | "
                  f"{a.sat_bot_pooled:+.2f} | {a.sat_mid:.2f} [{rg(a.mid_range)}] | {a.sat_top:.2f} [{rg(a.top_range)}] |")
        if sp.notes:
            print("\nNotes: " + "; ".join(sp.notes))


# ---------------------------------------------------------------------------
def _war9_rows(rows: Sequence[PitcherSeason]) -> list[PitcherSeason]:
    return [s for s in rows if s.ip >= MIN_IP]


def _r2(ys: Sequence[float], ps: Sequence[float], ws: Sequence[float]) -> float:
    sw = sum(ws)
    my = sum(w * y for w, y in zip(ws, ys)) / sw
    mp = sum(w * p for w, p in zip(ws, ps)) / sw
    pr_ = [p - mp + my for p in ps]
    sse = sum(w * (y - p) ** 2 for w, y, p in zip(ws, ys, pr_))
    sst = sum(w * (y - my) ** 2 for w, y in zip(ws, ys))
    return 1 - sse / sst


def _direct(train: Sequence[PitcherSeason], test: Sequence[PitcherSeason], has_pb: bool) -> list[float]:
    def feats(s: PitcherSeason) -> list[float]:
        f = [s.stuff, s.movement, s.control]
        if has_pb and s.pbabip is not None:
            f.append(s.pbabip)
        return f + [1.0 if s.sp else 0.0]
    by: dict[int, list[pr.Row]] = {}
    for s in _war9_rows(train):
        by.setdefault(s.season, []).append((feats(s), 9.0 * s.war / s.ip, s.ip))
    res = pr._pooled_ols(list(by.values()))
    assert res is not None
    beta, _, intercept, _, _ = res
    return [intercept + sum(b * x for b, x in zip(beta, feats(s))) for s in test]


def table_vs1(baseline: str) -> None:
    print("\n## V-S1: held-out WAR per 9 IP, IP-weighted R2 (slopes only: the scored season's mean is re-centred)")
    print("| scored | training | n | spine R2 | direct linear fit R2 | spine - direct | pass (>= -.02) |")
    print("|---|---|---|---|---|---|---|")
    data = {lg: load(lg, baseline) for lg in pc.LEAGUES}
    vals: list[float] = []
    for lg in PRIMARY:
        d, _ = data[lg]
        other = [x for x in PRIMARY if x != lg][0]
        for y in sorted({s.season for s in d.seasons}):
            test = _war9_rows(_sub(d.seasons, [y]))
            if not test:
                continue
            for label, train in ((f"{lg} other season(s)", [s for s in d.seasons if s.season != y]),
                                 (f"{other} (cross-league)", data[other][0].seasons)):
                if not train:
                    continue
                tool = d.movement_tool
                space = pr.fit_pitcher_run_space(train, movement_tool=tool, has_pbabip=d.has_pbabip)
                if space is None:
                    continue
                ys = [9.0 * s.war / s.ip for s in test]
                ws = [s.ip for s in test]
                spine = _r2(ys, [pr.war9(space, pr.tools_of(s), s.sp) for s in test], ws)
                direct = _r2(ys, _direct(train, test, d.has_pbabip), ws)
                if label.startswith(lg):
                    vals.append(spine)
                print(f"| {lg} {y} | {label} | {len(test)} | {spine:.3f} | {direct:.3f} | {spine - direct:+.3f} | {'yes' if spine - direct >= -0.02 else 'NO'} |")
    d, sp = data["emlb"]
    test = _war9_rows(d.seasons)
    ys, ws = [9.0 * s.war / s.ip for s in test], [s.ip for s in test]
    spine = _r2(ys, [pr.war9(sp, pr.tools_of(s), s.sp) for s in test], ws)
    direct = _r2(ys, _direct(d.seasons, test, d.has_pbabip), ws)
    print(f"| emlb {d.seasons[0].season} | in-sample (one season, no compatible training league) | {len(test)} | {spine:.3f} | {direct:.3f} | {spine - direct:+.3f} | reference |")
    print(f"\nMean held-out spine R2, same league other season(s): {sum(vals) / len(vals):.3f} (Phase A table: .438, rule: within .03).")
    print("Sign check: retained terms of every fitted league have the same sign in every season (the rule is applied in the fit); "
          "dropped terms are listed under `fit`.")


# ---------------------------------------------------------------------------
BANDS = ((20, 30), (30, 35), (35, 40), (40, 45), (45, 50), (50, 99))


def milb_rows(lg: str, year: int, snap: str, space: PitcherRunSpace, scale: str, baseline: str) -> list[dict[str, Any]]:
    conn = pc.conn_for(lg, baseline)
    conn.row_factory = sqlite3.Row
    rat = {int(r["player_id"]): r for r in conn.execute(
        "SELECT player_id, stf, mov, ctrl, hra FROM ratings_history WHERE snapshot_date = ?", (snap,))}
    out: list[dict[str, Any]] = []
    for r in conn.execute("""SELECT player_id, league_id, SUM(bf) bf, SUM(k) k, SUM(bb) bb, SUM(hra) hr
                             FROM pitching_stats WHERE split_id = 1 AND year = ? AND league_id IS NOT NULL
                             GROUP BY player_id, league_id HAVING SUM(bf) >= 60""", (year,)):
        q = rat.get(int(r["player_id"]))
        if q is None:
            continue
        n = lambda v: norm_continuous(v, scale)          # noqa: E731
        mov = n(q["hra"]) if space.movement_tool == "hra" else n(q["mov"])
        stuff, ctrl = n(q["stf"]), n(q["ctrl"])
        if None in (mov, stuff, ctrl):
            continue
        tools = {"stuff": stuff, "movement": mov, "control": ctrl, "pbabip": None}
        k, bb, hr = (pr.predict_rate(space.rates[t], tools) for t in ("K", "BB", "HR"))
        out.append({"env": int(r["league_id"]), "w": float(r["bf"]), "band": (stuff + mov + ctrl) / 3,        # type: ignore[operator]
                    "real": 13 * r["hr"] / r["bf"] + 3 * r["bb"] / r["bf"] - 2 * r["k"] / r["bf"],
                    "pred": 13 * hr + 3 * bb - 2 * k})
    conn.close()
    return out


def table_vs2(baseline: str) -> None:
    print("\n## V-S2: no-clamp check on MiLB pitcher-seasons (BF >= 60), runs per 9 = (13 HR% + 3 BB% - 2 K%) x BF/IP")
    print("Within each stats league (environment) the realized and predicted run values are centred on the environment mean, so only the "
          "rating-driven part is compared. Bands are the mean of stuff, movement tool and control. 'within 1 SE' compares the "
          "mean (realized - predicted) with its standard error.")
    print("| league-season | band | n | realized (runs/9) | spine (runs/9) | difference (se) | within 1 SE |")
    print("|---|---|---|---|---|---|---|")
    for lg in pc.LEAGUES:
        d, sp = load(lg, baseline)
        scale = pc.scale_for(lg, baseline)
        for y, snap in sorted(d.snapshots.items()):
            rows = milb_rows(lg, y, snap, sp, scale, baseline)
            by: dict[int, list[dict[str, Any]]] = {}
            for r in rows:
                by.setdefault(r["env"], []).append(r)
            for g in by.values():
                sw = sum(r["w"] for r in g)
                mr, mp = sum(r["w"] * r["real"] for r in g) / sw, sum(r["w"] * r["pred"] for r in g) / sw
                for r in g:
                    r["dr"], r["dp"] = (r["real"] - mr) * sp.bf_per_ip, (r["pred"] - mp) * sp.bf_per_ip
            for lo, hi in BANDS:
                g = [r for r in rows if lo <= r["band"] < hi]
                if len(g) < 30:
                    continue
                sw = sum(r["w"] for r in g)
                mr, mp = sum(r["w"] * r["dr"] for r in g) / sw, sum(r["w"] * r["dp"] for r in g) / sw
                diffs = [r["dr"] - r["dp"] for r in g]
                md = sum(r["w"] * x for r, x in zip(g, diffs)) / sw
                sd = (sum(r["w"] * (x - md) ** 2 for r, x in zip(g, diffs)) / sw) ** 0.5
                se = sd / (len(g) ** 0.5)
                print(f"| {lg} {y} | {lo}-{hi if hi < 99 else '+'} | {len(g)} | {mr:+.2f} | {mp:+.2f} | {md:+.2f} ({se:.2f}) | {'yes' if abs(md) <= se else 'no'} |")


# ---------------------------------------------------------------------------
def _hitter_prospects(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute("""SELECT p.player_id, p.age, f.bucket, r.tool_only_score tool
                           FROM prospect_fv f JOIN players p USING(player_id) JOIN ratings r USING(player_id)
                           WHERE f.level IN ('AAA','AA','A','A-Short','Rookie') AND p.age BETWEEN 17 AND 25
                             AND (p.role IS NULL OR p.role NOT IN (11,12,13)) AND r.tool_only_score IS NOT NULL
                             AND f.bucket NOT IN ('SP','RP')""").fetchall()


def _pitcher_prospects(conn: sqlite3.Connection, scale: str, tool: str, has_pb: bool) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    out = []
    for r in conn.execute("""SELECT p.player_id, p.age, p.role, r.stf, r.mov, r.hra, r.ctrl, r.pbabip, r.stm
                             FROM players p JOIN ratings r USING(player_id)
                             WHERE p.level IN ('2','3','4','5','6') AND p.age BETWEEN 17 AND 25 AND p.role IN (11,12,13)"""):
        n = lambda v: norm_continuous(v, scale)          # noqa: E731
        mov = n(r["hra"]) if tool == "hra" else n(r["mov"])
        if None in (n(r["stf"]), n(r["ctrl"]), mov):
            continue
        out.append({"sp": r["role"] == 11, "stamina": n(r["stm"]),
                    "tools": {"stuff": n(r["stf"]), "movement": mov, "control": n(r["ctrl"]), "pbabip": n(r["pbabip"]) if has_pb else None}})
    return out


def table_tails(baseline: str) -> None:
    print("\n## Tails: floor (current tools) of graded prospects aged 17-25 at levels Rookie to AAA, linear WAR vs the bottom anchor")
    print("Floor stands in for the bust end of the distribution until step 3 builds the paths. Hitters: tool-grade score -> runs -> WAR "
          "(unsaturated, the frozen run-space of the same generation) vs their `sat_bot`; pitchers: linear spine WAR vs the role's `sat_bot`. "
          "`bent` = after `saturate_war`.")
    print("Pitcher rows are shown twice: with the league's own bottom anchor and with the shrunk one (hitters have one).")
    print("| league | group | anchor | n | sat_bot | share below sat_bot | mean linear WAR of that share | same, bent | mean floor WAR, all (linear / bent) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for lg in pc.LEAGUES:
        d, sp = load(lg, baseline)
        scale = pc.scale_for(lg, baseline)
        conn = pc.conn_for(lg, baseline)
        rs = load_evaluation_context(pc.ROOT / "data" / "baselines" / baseline / "frozen" / lg).run_space or {}
        anchor, mapping = rs.get("anchor"), rs.get("comp_mapping")
        groups: list[tuple[str, list[float], float, dict[str, float]]] = []
        if anchor and mapping:
            lin = [runs_to_war(composite_to_runs(float(r["tool"]), dict(mapping), r["bucket"]), dict(anchor)) for r in _hitter_prospects(conn)]
            groups.append(("hitters | one", lin, float(anchor["sat_bot"]), dict(anchor)))
        pit = _pitcher_prospects(conn, scale, d.movement_tool, d.has_pbabip)
        for role in ("SP", "RP"):
            sel = [x for x in pit if x["sp"] == (role == "SP")]
            lin = [pr.linear_war(sp, x["tools"], x["sp"], x["stamina"]) for x in sel]
            for mode in ("league", "shrunk"):
                anc = pr.anchor_of(sp, role == "SP", mode)
                groups.append((f"pitchers {role} (label) | {mode}", lin, anc["sat_bot"], anc))
        for gname, lin, bot, anc in groups:
            name, _, mode_ = gname.partition(" | ")
            below = [w for w in lin if w < bot]
            bent_below = [saturate_war(w, anc) for w in below]
            allbent = [saturate_war(w, anc) for w in lin]
            f = lambda xs: f"{sum(xs) / len(xs):+.2f}" if xs else "—"          # noqa: E731
            print(f"| {lg} | {name} | {mode_} | {len(lin)} | {bot:+.2f} | {len(below) / len(lin):.1%} | {f(below)} | {f(bent_below)} | {f(lin)} / {f(allbent)} |")
        conn.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tables", nargs="*", default=["all"])
    ap.add_argument("--baseline", default=pc.BASELINE)
    a = ap.parse_args()
    which = {"fit": table_fit, "vs1": table_vs1, "vs2": table_vs2, "tails": table_tails}
    for t in (list(which) if "all" in a.tables else a.tables):
        which[t](a.baseline)


if __name__ == "__main__":
    main()
