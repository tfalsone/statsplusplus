#!/usr/bin/env python3
"""Hitter : pitcher imbalance of the prototype pitcher FV, per league (research only; frozen data, nothing written to a league).

Before step 4 of ``.kiro/specs/pitcher-evaluation/``: the step 3 prototype gives vMLB 10 pitcher prospects at FV >= 50 against
100 hitters, PPL 83 against 63, eMLB 19 against 17. This report splits the counts into the parts that produce them. Report
only: nothing is tuned.

    ceiling   spine WAR at potential ratings (full development), pitchers by game role label and by stored bucket, next to the
              hitters' ceiling WAR on the same ladder; FV >= 50 counts at full development
    develop   mean development reached by 27 per tool (path progress F), the league's own rates vs the blend; mean peak WAR
              and FV >= 50 under each; hitters' closure by 27 beside it
    role      share labelled RP, label vs stored bucket, innings volume by role, FV >= 50 with the role from the stored bucket
    anchors   FV >= 50 with the shrunk vs the league's own bottom anchor
    mlb       hitter / pitcher split of MLB WAR (last two complete seasons) next to the split of the prospects' summed expected
              positive peak WAR (mean of max(peak, 0))
    all       every table above plus the summary

    python3 scripts/research/pitcher_imbalance_report.py all [--baseline baseline-s112] [--rates pe4a-after] [--hitters pe4a-after]

Hitter values are the stored evaluation of the ``--hitters`` snapshot (players.csv: FV, tool grade, true ceiling); the hitter
distribution is rebuilt from those inputs with the league's run space (the reconstruction is checked against the stored FV).
Pitcher values are the step 3 prototype (``pitcher_dist_report.py proto``): ladder grade of the mean peak WAR on the absolute
ladder, FV-20 floor = the league's hitter ``sat_bot``, no penalties, shrunk bottom anchor unless stated.
"""
from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from pathlib import Path
from typing import Any, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pitcher_common as pc  # noqa: E402
from pitcher_dist_report import BASE, LEAGUES, ctx_for, with_spine  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data.prospect_valuation import level_key, outcome_context  # noqa: E402
from statsplusplus.evaluation import constants as K  # noqa: E402
from statsplusplus.evaluation import development_tools as dt  # noqa: E402
from statsplusplus.evaluation import pitcher_dist as pdist  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as pr  # noqa: E402
from statsplusplus.evaluation import service  # noqa: E402
from statsplusplus.evaluation.development import closure_at  # noqa: E402
from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR  # noqa: E402
from statsplusplus.evaluation.outcome_dist import outcome_distribution  # noqa: E402
from statsplusplus.evaluation.surplus import fv_from_peak_war  # noqa: E402

LADDER = K.FV_TO_PEAK_WAR_DEFAULT
WAR50 = float(LADDER[50])
HITTER_POINTS = 64


def _q(values: Sequence[float], f: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(f * (len(s) - 1) + 0.5))] if s else float("nan")


def _grade(war: float, floor: float) -> int:
    return int(5 * round(fv_from_peak_war(war, "COF", None, war_floor=floor) / 5))


def _pos(dist: Any) -> float:
    """Mean of max(peak, 0)."""
    if hasattr(dist, "values"):
        return sum(w * max(0.0, v) for w, v in zip(dist.weights, dist.values))
    return sum(w * max(0.0, v) for w, v in dist.points(HITTER_POINTS))


def _pct(n: int, d: int) -> str:
    return f"{n} ({100.0 * n / d:.1f} %)" if d else "-"


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

def hitters(ctx: Any, snap: str, lg: str) -> list[dict[str, Any]]:
    """Hitter prospects of the snapshot with the distribution rebuilt from the stored inputs."""
    oc = outcome_context(ctx)
    assert oc is not None
    floor = float(oc.war_floor or -1.0)
    out = []
    with open(BASE / snap / f"{lg}_players.csv") as f:
        for r in csv.DictReader(f):
            if r["hitter"] != "1" or r["prospect"] != "1" or not r["fv"] or not r["tool_only_score"] or not r["true_ceiling"]:
                continue
            d = outcome_distribution(float(r["tool_only_score"]), float(r["true_ceiling"]), float(r["age"]), level_key(r["level"]),
                                     r["bucket"], float(r["stat_confidence"] or 0.0), oc.prior, oc.comp_mapping, oc.run_anchor,
                                     oc.closure)
            out.append({"age": int(r["age"]), "fv": int(r["fv"]), "fvc": float(r["fv_continuous"]), "dist": d,
                        "fv_rebuilt": fv_from_peak_war(d.mean_war, r["bucket"], None, war_floor=floor),
                        "closure": closure_at(oc.closure, float(r["age"]))})
    return out


def pitchers(conn: sqlite3.Connection, scale: str, tool: str) -> list[dict[str, Any]]:
    """Pitcher prospects (the proto population) with the game role label and the stored bucket."""
    conn.row_factory = sqlite3.Row
    n = lambda v: norm_continuous(v, scale)          # noqa: E731
    out = []
    for r in conn.execute("""SELECT f.player_id, f.fv, f.bucket, p.age, p.role, r.stf, r.mov, r.hra, r.ctrl, r.pbabip, r.stm,
                                    r.pot_stf, r.pot_mov, r.pot_hra, r.pot_ctrl
                             FROM prospect_fv f JOIN players p USING(player_id) JOIN ratings r USING(player_id)
                             WHERE p.role IN (11, 12, 13) AND f.fv IS NOT NULL"""):
        mv, pmv = (n(r["hra"]), n(r["pot_hra"])) if tool == "hra" else (n(r["mov"]), n(r["pot_mov"]))
        cur = {"stuff": n(r["stf"]), "movement": mv, "control": n(r["ctrl"])}
        pot = {"stuff": n(r["pot_stf"]), "movement": pmv, "control": n(r["pot_ctrl"])}
        if any(v is None for v in (*cur.values(), *pot.values())):
            continue
        out.append({"pid": r["player_id"], "age": int(r["age"]), "label_sp": r["role"] == 11, "bucket_sp": r["bucket"] == "SP",
                    "stamina": n(r["stm"]), "cur": cur, "pot": pot, "pbabip": n(r["pbabip"]), "fv_stored": int(r["fv"])})
    return out


def own_rates(ctx: Any, tool: str) -> Any:
    """The league's own rates only (w ~ 1): the same reader with a vanishing blend constant."""
    return dt.pitcher_tool_rates(ctx.development_rates, PITCHER_TOOL_PRIOR, tool, bands=K.PITCHER_JOINT_BANDS, s0=1e-9,
                                 min_players=K.DEVELOPMENT_MIN_PLAYERS, break_sds=K.DEVELOPMENT_BREAK_SDS,
                                 joint_n=K.PITCHER_JOINT_N, joint_min_obs=K.PITCHER_JOINT_MIN_OBS)


def _mean_f(table: Any) -> tuple[float, float, float]:
    n = table.n
    return tuple(sum(p[i] for p in table.progress) / n for i in range(3))  # type: ignore[return-value]


def evaluate(args: argparse.Namespace, lg: str) -> dict[str, Any]:
    ctx, space = with_spine(ctx_for(args.baseline, args.rates, lg), args.baseline, lg)
    floor = float((ctx.run_space or {}).get("anchor", {}).get("sat_bot", -1.0))
    blend = service.pitcher_tool_rates(ctx)
    tabs = {"blend": pdist.path_tables(blend)}
    own_ok = (((ctx.development_rates or {}).get("pitchers") or {}).get("tools") or {}).get("stuff", {}).get("status") == "learned"
    if own_ok:
        own = own_rates(ctx, space.movement_tool)
        tabs["own"] = pdist.path_tables(own)
    ps = pitchers(pc.conn_for(lg, args.baseline), pc.scale_for(lg, args.baseline), space.movement_tool)
    for x in ps:
        for role in ("label", "bucket"):
            sp = x[f"{role}_sp"]
            for name, tb in tabs.items():
                for bottom in (("shrunk", "league") if (role, name) == ("label", "blend") else ("shrunk",)):
                    t = pdist.table_for(tb, x["age"])
                    d = pdist.pitcher_outcome(space, t, sp=sp, stamina=x["stamina"], cur=x["cur"], pot=x["pot"], pbabip=x["pbabip"],
                                              bottom=bottom)
                    x[f"d_{role}_{name}_{bottom}"] = d
                    if bottom == "shrunk":
                        x[f"F_{role}_{name}"] = _mean_f(t)
            x[f"lin_ceiling_{role}"] = pr.linear_war(space, {**x["pot"], "pbabip": x["pbabip"]}, sp, x["stamina"])
            x[f"ip_{role}"] = pr.expected_ip(space, sp, x["stamina"])
    for x in ps:
        for k in [k for k in x if k.startswith("d_")]:
            x["fv_" + k[2:]] = _grade(x[k].mean_war, floor)
            x["fvc_" + k[2:]] = _grade(x[k].ceiling_war, floor)
    # Hitters on the frozen league's own context (the development rates fv_calc graded them with), not the snapshot's rewrite.
    hs = hitters(load_evaluation_context(BASE / args.baseline / "frozen" / lg), args.hitters, lg)
    for h in hs:
        h["fv_ceiling"] = _grade(h["dist"].ceiling_war, floor)
    return {"ctx": ctx, "space": space, "floor": floor, "pitchers": ps, "hitters": hs, "own": own_ok,
            "hitter_anchor": (ctx.run_space or {}).get("anchor", {})}


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

def _groups(ps: list[dict[str, Any]]) -> list[tuple[str, str, list[dict[str, Any]]]]:
    return [("SP", "label", [x for x in ps if x["label_sp"]]), ("RP", "label", [x for x in ps if not x["label_sp"]]),
            ("SP", "bucket", [x for x in ps if x["bucket_sp"]]), ("RP", "bucket", [x for x in ps if not x["bucket_sp"]])]


def t_ladder(res: dict[str, dict[str, Any]]) -> None:
    print(f"## Ladder and anchors\n\nAbsolute ladder: FV 40 = {LADDER[40]} WAR, FV 50 = {LADDER[50]}, FV 60 = {LADDER[60]}. "
          "Saturation anchors (bot / mid / top; pitcher bottom shrunk / league):\n")
    print("| league | hitters | SP | RP |")
    print("|---|---|---|---|")
    for lg, r in res.items():
        a = r["hitter_anchor"]
        cells = [f"{a.get('sat_bot', 0):+.2f} / {a.get('sat_mid', 0):+.2f} / {a.get('sat_top', 0):+.2f}"]
        for role in ("SP", "RP"):
            s = r["space"].sat[role]
            cells.append(f"{s.sat_bot_shrunk:+.2f} ({s.sat_bot:+.2f}) / {s.sat_mid:+.2f} / {s.sat_top:+.2f}")
        print(f"| {lg} | " + " | ".join(cells) + " |")
    print()


def t_ceiling(res: dict[str, dict[str, Any]]) -> None:
    print("## Ceiling side: peak WAR at potential ratings (full development)\n")
    print("Saturated ceiling (both tails bent, the value the distribution's top path can reach); pitchers' linear spine WAR beside it.")
    print("'FV >= 50 at ceiling' = ladder grade of the ceiling WAR >= 50 (what full development would give).\n")
    print("| league | group | role from | n | ceiling P50 | P90 | P99 | max | share ceiling >= FV-50 WAR | FV >= 50 at ceiling | linear P50 / P90 / P99 / max |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for lg, r in res.items():
        hs = r["hitters"]
        c = [h["dist"].ceiling_war for h in hs]
        print(f"| {lg} | hitters | - | {len(hs)} | {_q(c, .5):+.2f} | {_q(c, .9):+.2f} | {_q(c, .99):+.2f} | {max(c):+.2f} | "
              f"{sum(v >= WAR50 for v in c) / len(c):.3f} | {_pct(sum(h['fv_ceiling'] >= 50 for h in hs), len(hs))} | - |")
        for role, src, sel in _groups(r["pitchers"]):
            if not sel:
                continue
            c = [x[f"d_{src}_blend_shrunk"].ceiling_war for x in sel]
            lin = [x[f"lin_ceiling_{src}"] for x in sel]
            print(f"| {lg} | {role} | {src} | {len(sel)} | {_q(c, .5):+.2f} | {_q(c, .9):+.2f} | {_q(c, .99):+.2f} | {max(c):+.2f} | "
                  f"{sum(v >= WAR50 for v in c) / len(c):.3f} | {_pct(sum(x[f'fvc_{src}_blend_shrunk'] >= 50 for x in sel), len(sel))} | "
                  f"{_q(lin, .5):+.2f} / {_q(lin, .9):+.2f} / {_q(lin, .99):+.2f} / {max(lin):+.2f} |")
    print()


def t_develop(res: dict[str, dict[str, Any]]) -> None:
    print("## Development side: share of the gap reached by 27\n")
    print("Pitchers: mean path progress F by 27 per tool (stuff / movement tool / control) at each prospect's age, averaged over the")
    print("prospects; 'own' = the league's own seasons only (w ~ 1), 'blend' = what the league runs on (vMLB w = .33, mostly PPL).")
    print("Hitters: the league's closure by 27 at each prospect's age (share of the score gap realized, stall and cuts included).")
    print("Realized share = (mean peak WAR - floor WAR) / (ceiling WAR - floor WAR), over prospects with a gap of at least 0.25 WAR.\n")
    print("| league | group | rates | n | F stuff | F movement | F control | realized share (WAR) | mean peak WAR | FV >= 50 |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for lg, r in res.items():
        hs = r["hitters"]
        wide = [h for h in hs if h["dist"].ceiling_war - h["dist"].floor_war >= 0.25]
        rs = sum((h["dist"].mean_war - h["dist"].floor_war) / (h["dist"].ceiling_war - h["dist"].floor_war) for h in wide) / max(1, len(wide))
        print(f"| {lg} | hitters | blend | {len(hs)} | closure {sum(h['closure'] for h in hs) / len(hs):.3f} | | | {rs:.3f} | "
              f"{sum(h['dist'].mean_war for h in hs) / len(hs):+.2f} | {_pct(sum(h['fv'] >= 50 for h in hs), len(hs))} |")
        for role, src, sel in _groups(r["pitchers"]):
            if src != "label" or not sel:
                continue
            for name in (("blend", "own") if r["own"] else ("blend",)):
                f = [sum(x[f"F_label_{name}"][i] for x in sel) / len(sel) for i in range(3)]
                ds = [x[f"d_label_{name}_shrunk"] for x in sel]
                wide_p = [d for d in ds if d.ceiling_war - d.floor_war >= 0.25]
                rsp = sum((d.mean_war - d.floor_war) / (d.ceiling_war - d.floor_war) for d in wide_p) / max(1, len(wide_p))
                print(f"| {lg} | {role} | {name} | {len(sel)} | {f[0]:.3f} | {f[1]:.3f} | {f[2]:.3f} | {rsp:.3f} | "
                      f"{sum(d.mean_war for d in ds) / len(ds):+.2f} | {_pct(sum(x[f'fv_label_{name}_shrunk'] >= 50 for x in sel), len(sel))} |")
    print()


def t_role(res: dict[str, dict[str, Any]]) -> None:
    print("## Role and innings\n")
    print("Label = game role (11 starter; 12 reliever, 13 closer). Bucket = today's stored evaluation bucket (`prospect_fv.bucket`).")
    print("IP = the spine's expected innings (role mean plus the stamina slope).\n")
    print("| league | pitchers | labelled RP | bucket RP | label SP -> bucket RP | label RP -> bucket SP | IP label SP / RP | IP bucket SP / RP | FV >= 50 by label (SP + RP) | by bucket (SP + RP) |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for lg, r in res.items():
        ps = r["pitchers"]
        n = len(ps)
        lab_rp = [x for x in ps if not x["label_sp"]]
        buc_rp = [x for x in ps if not x["bucket_sp"]]
        sp2rp = sum(x["label_sp"] and not x["bucket_sp"] for x in ps)
        rp2sp = sum((not x["label_sp"]) and x["bucket_sp"] for x in ps)

        def ip(sel: list[dict[str, Any]], key: str) -> str:
            return f"{sum(x[key] for x in sel) / len(sel):.0f}" if sel else "-"
        fl = (sum(x["fv_label_blend_shrunk"] >= 50 for x in ps if x["label_sp"]), sum(x["fv_label_blend_shrunk"] >= 50 for x in lab_rp))
        fb = (sum(x["fv_bucket_blend_shrunk"] >= 50 for x in ps if x["bucket_sp"]), sum(x["fv_bucket_blend_shrunk"] >= 50 for x in buc_rp))
        print(f"| {lg} | {n} | {_pct(len(lab_rp), n)} | {_pct(len(buc_rp), n)} | {sp2rp} | {rp2sp} | "
              f"{ip([x for x in ps if x['label_sp']], 'ip_label')} / {ip(lab_rp, 'ip_label')} | "
              f"{ip([x for x in ps if x['bucket_sp']], 'ip_bucket')} / {ip(buc_rp, 'ip_bucket')} | "
              f"{fl[0]} + {fl[1]} = {_pct(sum(fl), n)} | {fb[0]} + {fb[1]} = {_pct(sum(fb), n)} |")
    print()


def t_anchors(res: dict[str, dict[str, Any]]) -> None:
    print("## Bottom anchor\n")
    print("| league | role (label) | n | FV >= 50 shrunk | FV >= 50 league | mean peak WAR shrunk / league |")
    print("|---|---|---|---|---|---|")
    for lg, r in res.items():
        for role, src, sel in _groups(r["pitchers"]):
            if src != "label" or not sel:
                continue
            a = [x["d_label_blend_shrunk"].mean_war for x in sel]
            b = [x["d_label_blend_league"].mean_war for x in sel]
            print(f"| {lg} | {role} | {len(sel)} | {sum(x['fv_label_blend_shrunk'] >= 50 for x in sel)} | "
                  f"{sum(x['fv_label_blend_league'] >= 50 for x in sel)} | {sum(a) / len(a):+.2f} / {sum(b) / len(b):+.2f} |")
    print()


def _mlb_war(conn: sqlite3.Connection) -> list[tuple[int, float, float]]:
    """(year, hitter WAR, pitcher WAR) of the last two complete MLB seasons (top level, split 1; pitcher WAR blended)."""
    bat = dict(conn.execute("SELECT year, SUM(war) FROM batting_stats WHERE league_id IS NULL AND split_id = 1 GROUP BY year").fetchall())
    pit = dict(conn.execute("SELECT year, SUM((war + COALESCE(ra9war, war)) / 2.0) FROM pitching_stats "
                            "WHERE league_id IS NULL AND split_id = 1 GROUP BY year").fetchall())
    years = sorted(y for y in bat if y in pit)
    tot = {y: (bat[y] or 0.0) + (pit[y] or 0.0) for y in years}
    full = [y for y in years if tot[y] >= 0.5 * max(tot.values())]
    return [(y, float(bat[y]), float(pit[y])) for y in full[-2:]]


def _mlb_sp_share(conn: sqlite3.Connection, years: Sequence[int]) -> tuple[float, float]:
    """(starter share of MLB pitcher WAR, starter share of MLB pitchers) over ``years``; starter = GS >= 50 % of G (P2)."""
    q = ",".join("?" * len(years))
    rows = conn.execute(f"SELECT player_id, year, SUM(g), SUM(gs), SUM((war + COALESCE(ra9war, war)) / 2.0) FROM pitching_stats "
                        f"WHERE league_id IS NULL AND split_id = 1 AND year IN ({q}) GROUP BY player_id, year", list(years)).fetchall()
    sp = [r for r in rows if r[2] and r[3] >= 0.5 * r[2]]
    tot = sum(r[4] or 0.0 for r in rows)
    return sum(r[4] or 0.0 for r in sp) / tot if tot else float("nan"), len(sp) / len(rows) if rows else float("nan")


def t_mlb(res: dict[str, dict[str, Any]], baseline: str) -> None:
    print("## MLB check\n")
    print("MLB WAR: top-level rows, split 1, last two complete seasons (a season with under half the largest season's total WAR is")
    print("treated as in progress and skipped); pitcher WAR = (war + ra9war) / 2. Prospects: summed mean of max(peak, 0) (pitchers by")
    print("label, blend, shrunk anchor; hitters the rebuilt distribution).\n")
    print("| league | seasons | MLB hitter WAR | MLB pitcher WAR | pitcher share MLB | prospects hitter E+ | pitcher E+ | pitcher share prospects | pitcher share of FV >= 50 |")
    print("|---|---|---|---|---|---|---|---|---|")
    for lg, r in res.items():
        m = _mlb_war(pc.conn_for(lg, baseline))
        hw, pw = sum(x[1] for x in m), sum(x[2] for x in m)
        he = sum(_pos(h["dist"]) for h in r["hitters"])
        pe = sum(_pos(x["d_label_blend_shrunk"]) for x in r["pitchers"])
        hn = sum(h["fv"] >= 50 for h in r["hitters"])
        pn = sum(x["fv_label_blend_shrunk"] >= 50 for x in r["pitchers"])
        print(f"| {lg} | {', '.join(str(x[0]) for x in m)} | {hw:.0f} | {pw:.0f} | {pw / (hw + pw):.3f} | {he:.0f} | {pe:.0f} | "
              f"{pe / (he + pe):.3f} | {pn / max(1, hn + pn):.3f} ({pn} of {hn + pn}) |")
    print("\nBy role: MLB starters by usage (GS >= 50 % of G, per player-season); prospects by game role label. E+ per head = summed")
    print("mean of max(peak, 0) / prospects.\n")
    print("| league | MLB starter share of pitcher WAR | MLB starter share of pitchers | prospects labelled SP | SP share of pitcher E+ | E+ per head hitters / SP / RP |")
    print("|---|---|---|---|---|---|")
    for lg, r in res.items():
        conn = pc.conn_for(lg, baseline)
        m = _mlb_war(conn)
        war_sh, n_sh = _mlb_sp_share(conn, [x[0] for x in m])
        ps, hs = r["pitchers"], r["hitters"]
        sp = [x for x in ps if x["label_sp"]]
        rp = [x for x in ps if not x["label_sp"]]
        e_sp = sum(_pos(x["d_label_blend_shrunk"]) for x in sp)
        e_rp = sum(_pos(x["d_label_blend_shrunk"]) for x in rp)
        e_h = sum(_pos(h["dist"]) for h in hs)
        print(f"| {lg} | {war_sh:.3f} | {n_sh:.3f} | {len(sp) / len(ps):.3f} | {e_sp / (e_sp + e_rp):.3f} | "
              f"{e_h / len(hs):.3f} / {e_sp / max(1, len(sp)):.3f} / {e_rp / max(1, len(rp)):.3f} |")
    print("\nSupply at the top: MLB player-seasons at >= FV-50 WAR (2.0) per season (the two seasons above; hitters from batting WAR,")
    print("pitchers blended, starters by usage) against prospects whose ceiling (full development) reaches 2.0 WAR, and the ratio.\n")
    print("| league | MLB hitters >= 2.0 / season | prospects ceiling >= 2.0 | ratio | MLB SP >= 2.0 / season | SP ceiling >= 2.0 | ratio | MLB RP >= 2.0 / season | RP ceiling >= 2.0 | ratio |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for lg, r in res.items():
        conn = pc.conn_for(lg, baseline)
        yrs = [x[0] for x in _mlb_war(conn)]
        q = ",".join("?" * len(yrs))
        h2 = conn.execute(f"SELECT COUNT(*) FROM (SELECT player_id, year, SUM(war) w FROM batting_stats WHERE league_id IS NULL "
                          f"AND split_id = 1 AND year IN ({q}) GROUP BY player_id, year) WHERE w >= ?", [*yrs, WAR50]).fetchone()[0]
        pit = conn.execute(f"SELECT SUM(g), SUM(gs), SUM((war + COALESCE(ra9war, war)) / 2.0) FROM pitching_stats WHERE league_id IS NULL "
                           f"AND split_id = 1 AND year IN ({q}) GROUP BY player_id, year", yrs).fetchall()
        sp2 = sum(1 for g, gs, w in pit if g and gs >= 0.5 * g and (w or 0) >= WAR50)
        rp2 = sum(1 for g, gs, w in pit if g and gs < 0.5 * g and (w or 0) >= WAR50)
        ns = max(1, len(yrs))
        hc = sum(h["dist"].ceiling_war >= WAR50 for h in r["hitters"])
        sc = sum(x["d_label_blend_shrunk"].ceiling_war >= WAR50 for x in r["pitchers"] if x["label_sp"])
        rc = sum(x["d_label_blend_shrunk"].ceiling_war >= WAR50 for x in r["pitchers"] if not x["label_sp"])
        rat = lambda a, b: f"{a / b:.1f}" if b else "-"      # noqa: E731
        print(f"| {lg} | {h2 / ns:.0f} | {hc} | {rat(hc, h2 / ns)} | {sp2 / ns:.0f} | {sc} | {rat(sc, sp2 / ns)} | "
              f"{rp2 / ns:.0f} | {rc} | {rat(rc, rp2 / ns)} |")
    print()


def t_check(res: dict[str, dict[str, Any]]) -> None:
    print("## Hitter reconstruction check\n")
    print("The hitter distribution rebuilt from players.csv (tool grade, true ceiling, age, level, bucket, stat confidence) against the")
    print("stored FV: the stored value is the rebuilt grade minus the documented penalties, so it can only sit at or below it.\n")
    print("| league | hitters | rebuilt >= stored - .01 | rebuilt FV >= 50 | stored FV >= 50 |")
    print("|---|---|---|---|---|")
    for lg, r in res.items():
        hs = r["hitters"]
        ok = sum(h["fv_rebuilt"] >= h["fvc"] - 0.01 for h in hs)
        print(f"| {lg} | {len(hs)} | {ok / len(hs):.3f} | {sum(int(5 * round(h['fv_rebuilt'] / 5)) >= 50 for h in hs)} | "
              f"{sum(h['fv'] >= 50 for h in hs)} |")
    print()


def t_summary(res: dict[str, dict[str, Any]]) -> None:
    print("## Summary: FV >= 50 counts under each alternative (pitchers; one change at a time from the prototype)\n")
    print("| league | hitters | pitchers prototype (label, blend, shrunk) | own rates | role from bucket | league anchor | full development (ceiling) | hitters at full development |")
    print("|---|---|---|---|---|---|---|---|")
    for lg, r in res.items():
        ps, hs = r["pitchers"], r["hitters"]
        n = len(ps)
        own = _pct(sum(x["fv_label_own_shrunk"] >= 50 for x in ps), n) if r["own"] else "no own data"
        print(f"| {lg} | {_pct(sum(h['fv'] >= 50 for h in hs), len(hs))} | {_pct(sum(x['fv_label_blend_shrunk'] >= 50 for x in ps), n)} | "
              f"{own} | {_pct(sum(x['fv_bucket_blend_shrunk'] >= 50 for x in ps), n)} | "
              f"{_pct(sum(x['fv_label_blend_league'] >= 50 for x in ps), n)} | {_pct(sum(x['fvc_label_blend_shrunk'] >= 50 for x in ps), n)} | "
              f"{_pct(sum(h['fv_ceiling'] >= 50 for h in hs), len(hs))} |")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["ceiling", "develop", "role", "anchors", "mlb", "all"])
    p.add_argument("--baseline", default="baseline-s112")
    p.add_argument("--rates", default="pe4a-after", help="eval_baseline snapshot holding <league>_development_rates.json")
    p.add_argument("--hitters", default="pe4a-after", help="eval_baseline snapshot holding <league>_players.csv (hitter values)")
    args = p.parse_args()
    res = {lg: evaluate(args, lg) for lg in LEAGUES}
    if args.cmd == "all":
        t_check(res)
        t_summary(res)
        t_ladder(res)
    tables = {"ceiling": [t_ceiling], "develop": [t_develop], "role": [t_role], "anchors": [t_anchors],
              "mlb": [lambda r: t_mlb(r, args.baseline)]}
    for name, fns in tables.items():
        if args.cmd in (name, "all"):
            for fn in fns:
                fn(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
