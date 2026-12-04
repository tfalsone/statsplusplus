#!/usr/bin/env python3
"""Pitcher evaluation step 4 gate report (research only; reads evaluated frozen copies, writes nothing to a league).

Compares the before / after evaluated copies made by ``pitcher_step4_prepare.py`` (``--old`` from the previous commit's
code, ``--new`` from this tree; both run the refresh pipeline on the same frozen leagues) and recomputes what the stored
rows do not hold (distribution means, the league bottom anchor, the ladder counterfactual of the surplus).

    all       every table: tiers, moves, anchors, penalties, relievers, spot checks, roles, draft board, tails, invariants,
              surplus attribution, timing

    python3 scripts/research/pitcher_step4_report.py all [--old golden-pe5o] [--new golden-pe5n]
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous, norm_floor  # noqa: E402
from statsplusplus.data import evaluation_run as er  # noqa: E402
from statsplusplus.data.prospect_valuation import _stored_hitter_inputs  # noqa: E402
from statsplusplus.evaluation import pitcher_dist as pdist  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as pr  # noqa: E402
from statsplusplus.evaluation import service  # noqa: E402
from statsplusplus.evaluation.facet_runs import composite_to_runs, runs_to_war, saturate_war  # noqa: E402
from statsplusplus.evaluation.fv import ABSOLUTE_LADDER_BUCKET, fv_penalty  # noqa: E402
from statsplusplus.evaluation.surplus import fv_from_peak_war  # noqa: E402
from statsplusplus.models.outcome import OutcomeDist  # noqa: E402
from statsplusplus.models.player_evaluation import Overrides  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
SPOT = {"vmlb": "TB", "ppl": "CHC", "emlb": "ANA"}
TIERS = ("<=40", "45", "50", "55", "60+")
PITCH = ("fst", "snk", "crv", "sld", "chg", "splt", "cutt", "cir_chg", "scr", "frk", "kncrv", "knbl")
LEVEL_ORDER = ("MLB", "AAA", "AA", "A", "A-Short", "Rookie", "International", "College", "HS", "Draft")


def arsenal_role(pots: Any) -> str:
    """The former arsenal fallback (three pitches of potential 45+ = SP), set aside at the step 4 review; kept here so the
    agreement table of the step 4 report can be regenerated."""
    return "SP" if sum(1 for v in pots if v is not None and v >= 45.0) >= 3 else "RP"


def _q(v: Sequence[float], f: float) -> float:
    s = sorted(v)
    return s[min(len(s) - 1, int(f * (len(s) - 1) + 0.5))] if s else float("nan")


def _tier(fv: Optional[int]) -> Optional[str]:
    if fv is None:
        return None
    return "<=40" if fv <= 40 else "60+" if fv >= 60 else str(fv)


def _grade(war: float, floor: float) -> float:
    """The pitcher FV grade of a WAR (as calc_fv: the mean is clamped at the league floor before the ladder)."""
    return fv_from_peak_war(max(war, floor), ABSOLUTE_LADDER_BUCKET, None, war_floor=floor)


def _m(x: float) -> str:
    return f"{x / 1e6:,.1f}"


class League:
    def __init__(self, lg: str, old: str, new: str) -> None:
        self.lg = lg
        self.dir_old, self.dir_new = eb.BASE / old / lg, eb.BASE / new / lg
        self.c_old, self.c_new = sqlite3.connect(self.dir_old / "league.db"), sqlite3.connect(self.dir_new / "league.db")
        for c in (self.c_old, self.c_new):
            c.row_factory = sqlite3.Row
        self.ctx = load_evaluation_context(self.dir_new)
        self.scale = self.ctx.ratings_scale
        self.space = service.pitcher_run_space(self.ctx)
        self.tables = service.pitcher_path_tables(self.ctx)
        self.floor = float((self.ctx.run_space or {}).get("anchor", {}).get("sat_bot", -1.0))
        self.old = {r["player_id"]: dict(r) for r in self.c_old.execute("SELECT * FROM evaluated_player")}
        self.new = {r["player_id"]: dict(r) for r in self.c_new.execute("SELECT * FROM evaluated_player")}
        self.players = {r["player_id"]: dict(r) for r in self.c_new.execute(
            "SELECT player_id, name, role, pos, team_id, parent_team_id, organization_id FROM players")}
        from statsplusplus.config.league_config import LeagueConfig
        cfg = LeagueConfig(base_dir=self.dir_new)
        self.cfg = cfg
        role_map = {str(k): v for k, v in cfg.role_map.items()}
        self.inputs = {i.player_id: i for i in service.player_inputs(self.c_new, role_map, ratings_scale=self.scale)}
        self.ratings = {r["player_id"]: dict(r) for r in self.c_new.execute("SELECT * FROM latest_ratings")}
        self.dists: dict[int, Any] = {}

    def is_pitcher(self, pid: int) -> bool:
        i = self.inputs.get(pid)
        return bool(i and i.is_pitcher)

    def prospects(self, which: dict[int, dict[str, Any]], pitchers: bool) -> dict[int, dict[str, Any]]:
        return {p: r for p, r in which.items() if r["fv"] is not None and self.is_pitcher(p) == pitchers}

    def dist(self, pid: int, bottom: str = "shrunk", space: Any = None, inp: Any = None) -> Any:
        key = (pid, bottom) if space is None and inp is None else None
        if key is not None and key in self.dists:
            return self.dists[key]
        i = inp or self.inputs[pid]
        x = er.pitcher_dist_inputs(i, self.space.movement_tool, self.scale)
        if x is None:
            return None
        d = pdist.pitcher_outcome(space or self.space, pdist.table_for(self.tables, x["age"]), sp=x["sp"], stamina=x["stamina"],
                                  cur=x["cur"], pot=x["pot"], pbabip=x["pbabip"], bottom=bottom)
        if key is not None:
            self.dists[key] = d
        return d

    def penalty(self, pid: int) -> float:
        r = self.ratings.get(pid) or {}
        nf = lambda v: norm_floor(v or 0, self.scale)          # noqa: E731
        return fv_penalty(str(r.get("acc") or "N"), self.is_pitcher(pid), nf(r.get("cntct_l")), nf(r.get("cntct_r")),
                          nf(r.get("stf_l")), nf(r.get("stf_r")))

    def name(self, pid: int) -> str:
        return str((self.players.get(pid) or {}).get("name") or pid)


# ---------------------------------------------------------------------------

def t_tiers(Ls: dict[str, League]) -> None:
    print("## Tier counts (prospects; FV <=40 / 45 / 50 / 55 / 60+)\n")
    print("| league | group | before | after | after - before at FV >= 50 |")
    print("|---|---|---|---|---|")
    for lg, L in Ls.items():
        for name, pit, buckets in (("hitters", False, None), ("SP", True, ("SP",)), ("RP", True, ("RP",))):
            cells = []
            n50 = []
            for which in (L.old, L.new):
                pros = [r for r in L.prospects(which, pit).values() if buckets is None or r["bucket"] in buckets]
                cnt = {t: sum(1 for r in pros if _tier(r["fv"]) == t) for t in TIERS}
                cells.append(" / ".join(str(cnt[t]) for t in TIERS) + f" (n {len(pros)})")
                n50.append(sum(1 for r in pros if r["fv"] >= 50))
            print(f"| {lg} | {name} | {cells[0]} | {cells[1]} | {n50[1] - n50[0]:+d} ({n50[0]} -> {n50[1]}) |")
    print()


def t_moves(Ls: dict[str, League]) -> None:
    print("## Largest FV moves (pitcher prospects, continuous FV)\n")
    for lg, L in Ls.items():
        both = [p for p in L.prospects(L.new, True) if p in L.old and L.old[p]["fv"] is not None]
        mv = sorted(both, key=lambda p: L.new[p]["fv_continuous"] - L.old[p]["fv_continuous"])
        moved = [L.new[p]["fv_continuous"] - L.old[p]["fv_continuous"] for p in both]
        lost = [p for p in L.prospects(L.old, True) if p not in L.new or L.new[p]["fv"] is None]
        gained = [p for p in L.prospects(L.new, True) if p not in L.old or L.old[p]["fv"] is None]
        print(f"### {lg}: {len(both)} graded before and after; mean move {sum(moved) / max(1, len(moved)):+.1f}, "
              f"P10 / P50 / P90 {_q(moved, .1):+.1f} / {_q(moved, .5):+.1f} / {_q(moved, .9):+.1f}; "
              f"graded only before {len(lost)}, only after {len(gained)}\n")
        print("| direction | player | age | level | bucket before -> after | FV before -> after (continuous) | mean peak WAR |")
        print("|---|---|---|---|---|---|---|")
        for label, sel in (("up", mv[::-1][:10]), ("down", mv[:10])):
            for p in sel:
                o, n = L.old[p], L.new[p]
                d = L.dist(p)
                print(f"| {label} | {L.name(p)} | {n['age']} | {n['level']} | {o['bucket']} -> {n['bucket']} | "
                      f"{o['fv']} -> {n['fv']} ({o['fv_continuous']:.1f} -> {n['fv_continuous']:.1f}) | {d.mean_war:+.2f} |")
        print()


def _evaluate(L: League, ids: Optional[list[int]] = None, overrides: Optional[Overrides] = None, env: Any = None) -> dict[int, Any]:
    return service.evaluate(L.c_new, ids, L.ctx, overrides, env=env)


def t_anchors(Ls: dict[str, League]) -> None:
    print("## Bottom anchor: shrunk (default) vs the league's own\n")
    print("Whole evaluation re-run with the league anchor (nothing stored). Cells: FV <=40 / 45 / 50 / 55 / 60+; pitcher "
          "prospect surplus total ($M, legacy surplus path) by level.\n")
    print("| league | role | anchor (SP / RP bottom) | tiers | FV >= 50 | surplus total $M | moved FV |")
    print("|---|---|---|---|---|---|---|")
    surplus_lv: dict[str, dict[str, dict[str, float]]] = {}
    for lg, L in Ls.items():
        orig = pdist.anchor_of          # the evaluation always uses the shrunk anchor; read the league's for this table
        try:
            pdist.anchor_of = lambda space, sp, bottom="shrunk": orig(space, sp, "league")   # type: ignore[assignment]
            lev = _evaluate(L)
        finally:
            pdist.anchor_of = orig
        shr = L.new
        for role in ("SP", "RP"):
            a = L.space.sat[role]
            for name, get in (("shrunk", lambda p: shr.get(p)), ("league", lambda p: (lambda e: e and {
                    "fv": e.fv, "surplus": e.surplus, "level": e.level, "bucket": e.bucket})(lev.get(p)))):
                rows = [get(p) for p in L.prospects(shr, True) if shr[p]["bucket"] == role]
                rows = [r for r in rows if r and r["fv"] is not None]
                cnt = {t: sum(1 for r in rows if _tier(r["fv"]) == t) for t in TIERS}
                moved = sum(1 for p in L.prospects(shr, True) if shr[p]["bucket"] == role and lev.get(p) is not None
                            and lev[p].fv != shr[p]["fv"])
                bot = a.sat_bot_shrunk if name == "shrunk" else a.sat_bot
                tot = sum(r["surplus"] or 0 for r in rows)
                print(f"| {lg} | {role} | {name} ({bot:+.2f}) | {' / '.join(str(cnt[t]) for t in TIERS)} | "
                      f"{sum(1 for r in rows if r['fv'] >= 50)} | {_m(tot)} | {moved if name == 'league' else '-'} |")
                for r in rows:
                    surplus_lv.setdefault(lg, {}).setdefault(f"{role} {name}", {}).setdefault(r["level"], 0.0)
                    surplus_lv[lg][f"{role} {name}"][r["level"]] += r["surplus"] or 0
    print("\nPitcher prospect surplus by level ($M), shrunk / league anchor:\n")
    print("| league | role | " + " | ".join(LEVEL_ORDER) + " |")
    print("|---|---|" + "---|" * len(LEVEL_ORDER))
    for lg, d in surplus_lv.items():
        for role in ("SP", "RP"):
            s, l_ = d.get(f"{role} shrunk", {}), d.get(f"{role} league", {})
            print(f"| {lg} | {role} | " + " | ".join(
                (f"{_m(s.get(lv, 0))} / {_m(l_.get(lv, 0))}" if lv in s or lv in l_ else "-") for lv in LEVEL_ORDER) + " |")
    print()


def t_penalties(Ls: dict[str, League]) -> None:
    print("## Penalty counts (prospects, after): Acc=L -5, weak platoon split -5 (hitters contact, pitchers stuff)\n")
    print("| league | group | prospects | Acc=L | weak split | both | any |")
    print("|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        for name, pit in (("hitters", False), ("pitchers", True)):
            pros = L.prospects(L.new, pit)
            acc = split = both = 0
            for p in pros:
                r = L.ratings.get(p) or {}
                a = (r.get("acc") or "") == "L"
                pen = L.penalty(p)
                s = pen - (5.0 if a else 0.0) > 0
                acc += a
                split += s
                both += a and s
            anyp = sum(1 for p in pros if L.penalty(p) > 0)
            n = len(pros)
            print(f"| {lg} | {name} | {n} | {acc} ({100 * acc / n:.1f} %) | {split} ({100 * split / n:.1f} %) | {both} | "
                  f"{anyp} ({100 * anyp / n:.1f} %) |")
    print()


def t_relievers(Ls: dict[str, League]) -> None:
    print("## Relievers\n")
    print("Bust % = P(peak < FV-40 WAR 0.5), Star % = P(peak >= FV-60 WAR 4.2), on the absolute ladder (definitions unchanged).\n")
    print("| league | RP prospects | FV <=40 / 45 / 50 / 55 / 60+ | Bust % P10 / P50 / P90 | Star % P50 / P90 / max | Bust % median by FV (<=40 / 45 / 50+) |")
    print("|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        rp = [r for r in L.prospects(L.new, True).values() if r["bucket"] == "RP" and r["bust_pct"] is not None]
        b = [r["bust_pct"] for r in rp]
        s = [r["star_pct"] for r in rp]
        cnt = {t: sum(1 for r in rp if _tier(r["fv"]) == t) for t in TIERS}
        by = [_q([r["bust_pct"] for r in rp if (r["fv"] <= 40 if t == 0 else r["fv"] == 45 if t == 1 else r["fv"] >= 50)], .5)
              for t in range(3)]
        print(f"| {lg} | {len(rp)} | {' / '.join(str(cnt[t]) for t in TIERS)} | {_q(b, .1):.0f} / {_q(b, .5):.0f} / {_q(b, .9):.0f} | "
              f"{_q(s, .5):.1f} / {_q(s, .9):.1f} / {max(s) if s else 0:.1f} | {' / '.join(f'{v:.0f}' for v in by)} |")
    print("\nNamed closers (game label closer), prospects, best FV first:\n")
    print("| league | player | age | level | FV (continuous) | mean peak WAR | Bust % | Star % | if it works FV | FV before |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        cl = [p for p, r in L.prospects(L.new, True).items() if (L.players.get(p) or {}).get("role") == 13]
        cl.sort(key=lambda p: -L.new[p]["fv_continuous"])
        for p in cl[:6]:
            r, d = L.new[p], L.dist(p)
            o = L.old.get(p) or {}
            print(f"| {lg} | {L.name(p)} | {r['age']} | {r['level']} | {r['fv']} ({r['fv_continuous']:.1f}) | {d.mean_war:+.2f} | "
                  f"{r['bust_pct']:.0f} | {r['star_pct']:.1f} | {r['fv_if_works']:.1f} | {o.get('fv')} |")
    print("\nNote for `outcome-presentation`: a reliever's Bust % is measured against the absolute WAR floor of FV 40 (0.5 WAR"
          " a season), not against the role; a useful middle reliever who peaks at 0.4 WAR counts as a bust. The panel must"
          " explain role-relative expectations.\n")


def t_spot(Ls: dict[str, League]) -> None:
    print("## Spot checks\n")
    for lg, L in Ls.items():
        tid = next((t for t, ab in L.cfg.team_abbr_map.items() if ab == SPOT[lg]), None)
        org = [p for p, r in L.prospects(L.new, True).items() if tid in (
            (L.players.get(p) or {}).get("parent_team_id"), (L.players.get(p) or {}).get("organization_id"),
            (L.players.get(p) or {}).get("team_id"))]
        org.sort(key=lambda p: -L.new[p]["fv_continuous"])
        print(f"### {lg} {SPOT[lg]} pitcher prospects ({len(org)}; top 15 by FV)\n")
        print("| player | age | level | bucket (label) | FV before -> after | floor / mean / ceiling WAR | Bust % | Star % | surplus before -> after $M |")
        print("|---|---|---|---|---|---|---|---|---|")
        for p in org[:15]:
            r, d, o = L.new[p], L.dist(p), L.old.get(p) or {}
            lab = {11: "SP", 12: "RP", 13: "CL"}.get((L.players.get(p) or {}).get("role"), "?")
            print(f"| {L.name(p)} | {r['age']} | {r['level']} | {r['bucket']} ({lab}) | {o.get('fv')} -> {r['fv']} | "
                  f"{d.floor_war:+.2f} / {d.mean_war:+.2f} / {d.ceiling_war:+.2f} | {r['bust_pct']:.0f} | {r['star_pct']:.1f} | "
                  f"{_m(o.get('surplus') or 0)} -> {_m(r['surplus'] or 0)} |")
        print()
    L = Ls["ppl"]
    low = []
    for p in L.prospects(L.new, True):
        i = L.inputs[p]
        stf, ctrl = norm_continuous(i.row.get("Stf"), L.scale), norm_continuous(i.row.get("Ctrl"), L.scale)
        if (stf is not None and stf < 30) or (ctrl is not None and ctrl < 30):
            low.append(p)
    low.sort(key=lambda p: -L.new[p]["fv_continuous"])
    fv50 = sum(1 for p in low if L.new[p]["fv"] >= 50)
    print(f"### PPL pitcher prospects with current stuff or control below 30: {len(low)} (FV >= 50: {fv50}); top 12 by FV\n")
    print("| player | age | level | bucket | stuff / control now | FV | floor / mean WAR | Bust % | surplus $M |")
    print("|---|---|---|---|---|---|---|---|---|")
    for p in low[:12]:
        r, d, i = L.new[p], L.dist(p), L.inputs[p]
        print(f"| {L.name(p)} | {r['age']} | {r['level']} | {r['bucket']} | {norm_continuous(i.row.get('Stf'), L.scale):.0f} / "
              f"{norm_continuous(i.row.get('Ctrl'), L.scale):.0f} | {r['fv']} | {d.floor_war:+.2f} / {d.mean_war:+.2f} | "
              f"{r['bust_pct']:.0f} | {_m(r['surplus'] or 0)} |")
    print()


def t_roles(Ls: dict[str, League]) -> None:
    print("## Role: bucket flips (every evaluated pitcher) and the arsenal fallback\n")
    print("| league | pitchers | SP -> RP | RP -> SP | of which prospects (SP->RP / RP->SP) | flips with MLB usage deciding | label disagrees with the old rule |")
    print("|---|---|---|---|---|---|---|")
    ex: list[str] = []
    for lg, L in Ls.items():
        both = [p for p in L.new if p in L.old and L.is_pitcher(p)]
        s2r = [p for p in both if L.old[p]["bucket"] == "SP" and L.new[p]["bucket"] == "RP"]
        r2s = [p for p in both if L.old[p]["bucket"] == "RP" and L.new[p]["bucket"] == "SP"]
        pro = lambda sel: sum(1 for p in sel if L.new[p]["fv"] is not None)                 # noqa: E731
        usage = sum(1 for p in s2r + r2s if L.inputs[p].usage_role is not None)
        lab = {11: "SP", 12: "RP", 13: "RP"}
        disagree = sum(1 for p in both if lab.get((L.players.get(p) or {}).get("role")) != L.old[p]["bucket"])
        print(f"| {lg} | {len(both)} | {len(s2r)} | {len(r2s)} | {pro(s2r)} / {pro(r2s)} | {usage} | {disagree} |")
        for kind, sel in (("SP -> RP", s2r), ("RP -> SP", r2s)):
            sel = sorted(sel, key=lambda p: -(L.new[p]["fv_continuous"] or L.new[p]["peak_war"] or 0))[:4]
            for p in sel:
                i = L.inputs[p]
                ex.append(f"| {lg} | {kind} | {L.name(p)} | {L.new[p]['level']} | {lab.get((L.players.get(p) or {}).get('role'), '?')} | "
                          f"{i.usage_role or '-'} | {norm_continuous(i.stamina, L.scale) if i.stamina is not None else float('nan'):.0f} | "
                          f"{L.old[p]['fv']} -> {L.new[p]['fv']} |")
    print("\nExamples (best FV first):\n")
    print("| league | flip | player | level | label | MLB usage | stamina | FV before -> after |")
    print("|---|---|---|---|---|---|---|---|")
    print("\n".join(ex))
    print("\nArsenal fallback (three or more pitches with potential >= 45) against the label, labelled pitcher prospects:\n")
    print("| league | labelled starters: arsenal says SP | labelled relievers / closers: arsenal says RP | agreement |")
    print("|---|---|---|---|")
    for lg, L in Ls.items():
        sp_ok = sp_n = rp_ok = rp_n = 0
        for p in L.prospects(L.new, True):
            role = (L.players.get(p) or {}).get("role")
            r = L.ratings.get(p) or {}
            a = arsenal_role(norm_continuous(r.get("pot_" + k), L.scale) if r.get("pot_" + k) is not None else None for k in PITCH)
            if role == 11:
                sp_n += 1
                sp_ok += a == "SP"
            elif role in (12, 13):
                rp_n += 1
                rp_ok += a == "RP"
        print(f"| {lg} | {sp_ok} of {sp_n} ({100 * sp_ok / max(1, sp_n):.0f} %) | {rp_ok} of {rp_n} ({100 * rp_ok / max(1, rp_n):.0f} %) | "
              f"{100 * (sp_ok + rp_ok) / max(1, sp_n + rp_n):.0f} % |")
    print("\nNo evaluated pitcher lacks a game label in the three frozen leagues, so the fallback decides no bucket here.\n")


def t_board(Ls: dict[str, League], old: str, new: str) -> None:
    print("## Draft board (each league's draft pool, draft_value order)\n")
    print("| league | pool | top 50: players changed | RPs in top 50 before / after | RP median rank before -> after | top 10 changed |")
    print("|---|---|---|---|---|---|")
    moves: list[str] = []
    for lg, L in Ls.items():
        try:
            a = json.loads((eb.BASE / old / f"{lg}_board.json").read_text())
            b = json.loads((eb.BASE / new / f"{lg}_board.json").read_text())
        except FileNotFoundError:
            print(f"| {lg} | no board file | | | | |")
            continue
        ra = {e["pid"]: i + 1 for i, e in enumerate(a)}
        rb = {e["pid"]: i + 1 for i, e in enumerate(b)}
        top_a, top_b = [e["pid"] for e in a[:50]], [e["pid"] for e in b[:50]]
        rp_a = [e for e in a if e["bucket"] == "RP"]
        rp_b = [e for e in b if e["bucket"] == "RP"]
        med = lambda rs, r: _q([r[e["pid"]] for e in rs], .5) if rs else float("nan")   # noqa: E731
        print(f"| {lg} | {len(a)} | {len(set(top_b) - set(top_a))} | {sum(1 for e in a[:50] if e['bucket'] == 'RP')} / "
              f"{sum(1 for e in b[:50] if e['bucket'] == 'RP')} | {med(rp_a, ra):.0f} -> {med(rp_b, rb):.0f} | "
              f"{len(set(top_b[:10]) - set(top_a[:10]))} |")
        common = [p for p in rb if p in ra]
        bucket_b = {e["pid"]: e["bucket"] for e in b}
        rps = sorted((p for p in common if bucket_b[p] == "RP"), key=lambda p: ra[p] - rb[p], reverse=True)[:5]
        for p in rps:
            moves.append(f"| {lg} | {L.name(p)} | RP | {ra[p]} -> {rb[p]} |")
        entrants = [p for p in top_b if p not in top_a][:5]
        for p in entrants:
            moves.append(f"| {lg} | {L.name(p)} (new in top 50) | {bucket_b[p]} | {ra.get(p, '-')} -> {rb[p]} |")
    print("\nLargest RP moves up and new top-50 entries:\n")
    print("| league | player | bucket | rank before -> after |")
    print("|---|---|---|---|")
    print("\n".join(moves))
    print()


def _hitter_lin(L: League, inp: dict[str, Any]) -> Optional[OutcomeDist]:
    d = inp["dist"]
    rs = L.ctx.run_space or {}
    mp, an = rs.get("comp_mapping"), rs.get("anchor")
    pe = inp["pe"]
    lin = lambda s: runs_to_war(composite_to_runs(float(s), dict(mp), pe["bucket"]), dict(an))     # noqa: E731
    return replace(d, floor_war=lin(inp["r"]["tool_only_score"]), ceiling_war=lin(pe["ceiling"]))


def t_tails(Ls: dict[str, League]) -> None:
    print("## Tails: mass and mean WAR below the bottom anchor (prospects)\n")
    print("Linear = WAR before saturate_war (hitters: the same mixture with unsaturated endpoints, 64 points per player; "
          "pitchers: every path's linear spine WAR). Mass = share of all prospects' distribution weight whose linear WAR is "
          "below the role's bottom anchor; the mean WAR of that mass linear and after the bend; and the mean WAR of the "
          "whole prospect distribution with and without the bottom bend (top bend kept).\n")
    print("| league | group | bottom anchor | mass below | mean of that mass linear -> bent | mean WAR without / with bottom bend |")
    print("|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        an = (L.ctx.run_space or {}).get("anchor", {})
        hb = float(an.get("sat_bot", -1))
        mass = tot = lin_sum = bent_sum = all_top = all_both = 0.0
        for p in L.prospects(L.new, False):
            inp = _stored_hitter_inputs(L.c_new, L.ctx, p)
            if inp is None:
                continue
            ld = _hitter_lin(L, inp)
            if ld is None:
                continue
            for w, v in ld.points(64):
                tot += w
                b = saturate_war(v, dict(an))
                top = v if v < an["sat_mid"] else b
                all_top += w * top
                all_both += w * b
                if v < hb:
                    mass += w
                    lin_sum += w * v
                    bent_sum += w * b
        print(f"| {lg} | hitters | {hb:+.2f} | {100 * mass / tot:.1f} % | {lin_sum / max(1e-9, mass):+.2f} -> {bent_sum / max(1e-9, mass):+.2f} | "
              f"{all_top / tot:+.2f} / {all_both / tot:+.2f} |")
        for role, sp in (("SP", True), ("RP", False)):
            a = pr.anchor_of(L.space, sp, "shrunk")
            mass = tot = lin_sum = bent_sum = all_top = all_both = 0.0
            for p, r in L.prospects(L.new, True).items():
                if r["bucket"] != role:
                    continue
                x = er.pitcher_dist_inputs(L.inputs[p], L.space.movement_tool, L.scale)
                if x is None:
                    continue
                const, coef = pr.linear_form(L.space, sp, x["stamina"], x["pbabip"])
                cs = [x["cur"][t] for t in pdist.TOOLS]
                ps = [max(x["cur"][t], min(80.0, x["pot"][t])) for t in pdist.TOOLS]
                base = const + sum(coef[t] * c for t, c in zip(pdist.TOOLS, cs))
                gaps = [coef[t] * (q - c) for t, q, c in zip(pdist.TOOLS, ps, cs)]
                tb = pdist.table_for(L.tables, x["age"])
                w = 1.0 / tb.n
                for prog in tb.progress:
                    v = base + sum(g * f for g, f in zip(gaps, prog))
                    b = saturate_war(v, a)
                    tot += w
                    all_top += w * (v if v < a["sat_mid"] else b)
                    all_both += w * b
                    if v < a["sat_bot"]:
                        mass += w
                        lin_sum += w * v
                        bent_sum += w * b
            print(f"| {lg} | {role} | {a['sat_bot']:+.2f} | {100 * mass / max(1e-9, tot):.1f} % | "
                  f"{lin_sum / max(1e-9, mass):+.2f} -> {bent_sum / max(1e-9, mass):+.2f} | {all_top / max(1e-9, tot):+.2f} / {all_both / max(1e-9, tot):+.2f} |")
    print()


def t_invariants(Ls: dict[str, League]) -> None:
    print("## Invariants (pitcher prospects)\n")
    print("Monotonicity: 300 sampled prospects per league, +1 point on each current tool and each potential tool in turn; the "
          "continuous FV (penalties included) must not fall. Ceiling: FV continuous <= ladder grade of the distribution's "
          "ceiling WAR, every prospect.\n")
    print("| league | checks | FV fell | largest fall | prospects | FV above the ceiling grade |")
    print("|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        pros = list(L.prospects(L.new, True))
        rng = random.Random(4)
        sample = rng.sample(pros, min(300, len(pros)))
        fell = checks = 0
        worst = 0.0
        for p in sample:
            i = L.inputs[p]
            base = L.dist(p)
            if base is None:
                continue
            f0 = _grade(base.mean_war, L.floor)
            mv = ("Hra", "PotHra") if L.space.movement_tool == "hra" else ("Mov", "PotMov")
            for key in ("Stf", mv[0], "Ctrl", "PotStf", mv[1], "PotCtrl"):
                row = dict(i.row)
                attr = {"Hra": "hra", "PotHra": "pot_hra"}.get(key)
                # one rating point on the 20-80 scale, in the league's stored scale
                step = 1.0 if L.scale == "20-80" else (100.0 - 1.0) / 60.0 if L.scale == "1-100" else 19.0 / 60.0
                if attr:
                    cur = getattr(i, attr)
                    if cur is None:
                        continue
                    j = replace(i, **{attr: cur + step})
                else:
                    if row.get(key) is None:
                        continue
                    row[key] = row[key] + step
                    j = replace(i, row=row)
                d = L.dist(p, inp=j)
                f1 = _grade(d.mean_war, L.floor)
                checks += 1
                if f1 < f0 - 1e-9:
                    fell += 1
                    worst = max(worst, f0 - f1)
        above = 0
        for p in pros:
            d = L.dist(p)
            if d is not None and L.new[p]["fv_continuous"] > _grade(d.ceiling_war, L.floor) + 1e-6:
                above += 1
        print(f"| {lg} | {checks} | {fell} | {worst:.3f} | {len(pros)} | {above} |")
    print()


def t_surplus(Ls: dict[str, League]) -> None:
    print("## Pitcher surplus (legacy path, unchanged code) and what moved it\n")
    print("Pitcher prospects: surplus before (old code) and after. 'Ladder counterfactual' re-prices each prospect with the "
          "FV his new mean peak WAR would get on the league's old per-role ladder (`FV_TO_PEAK_WAR_SP/RP`, minus his "
          "penalty), so after - counterfactual = the ladder change and counterfactual - before = the FV (expected-WAR, "
          "role and calibrated-table) change.\n")
    print("| league | role | n | surplus before $M | counterfactual $M | after $M | ladder part $M | FV part $M |")
    print("|---|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        env = service.build_env(L.c_new, L.ctx)
        for role in ("SP", "RP"):
            ids = [p for p, r in L.prospects(L.new, True).items() if r["bucket"] == role and p in L.old]
            before = after = cf = 0.0
            for p in ids:
                d = L.dist(p)
                fvr = fv_from_peak_war(max(d.mean_war, L.floor), role, L.ctx.weights, war_floor=L.floor) - L.penalty(p)
                ev = _evaluate(L, [p], Overrides(fv_continuous=max(20.0, fvr)), env=env).get(p)
                cf += ev.surplus if ev else 0
                before += L.old[p]["surplus"] or 0
                after += L.new[p]["surplus"] or 0
            print(f"| {lg} | {role} | {len(ids)} | {_m(before)} | {_m(cf)} | {_m(after)} | {_m(after - cf)} | {_m(cf - before)} |")
    print("\nEstablished pitchers (no FV): the calibrated per-role tables move with the new role (calibrate's bucket):\n")
    print("| league | established pitchers | tool_war changed | mean change of tool_war | surplus total before -> after $M | "
          "of which bucket flipped (n: before -> after $M) | unflipped (before -> after $M) | "
          "FV_TO_PEAK_WAR_SP at 50 before -> after | RP at 50 before -> after |")
    print("|---|---|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        est = [p for p in L.new if p in L.old and L.is_pitcher(p) and L.new[p]["fv"] is None and L.old[p]["fv"] is None]
        ch = [(L.new[p]["tool_war"] or 0) - (L.old[p]["tool_war"] or 0) for p in est]
        so = sum(L.old[p]["surplus"] or 0 for p in est)
        sn = sum(L.new[p]["surplus"] or 0 for p in est)
        wo = load_evaluation_context(L.dir_old).weights.raw
        wn = L.ctx.weights.raw
        g = lambda w, k: (w.get(k) or {}).get("50")                                     # noqa: E731
        fl = [p for p in est if L.old[p]["bucket"] != L.new[p]["bucket"]]
        un = [p for p in est if L.old[p]["bucket"] == L.new[p]["bucket"]]
        ss = lambda sel, w: sum((w[p]["surplus"] or 0) for p in sel)                    # noqa: E731
        print(f"| {lg} | {len(est)} | {sum(1 for v in ch if abs(v) > 1e-9)} | {sum(ch) / max(1, len(ch)):+.3f} | {_m(so)} -> {_m(sn)} | "
              f"{len(fl)}: {_m(ss(fl, L.old))} -> {_m(ss(fl, L.new))} | {_m(ss(un, L.old))} -> {_m(ss(un, L.new))} | "
              f"{g(wo, 'FV_TO_PEAK_WAR_SP')} -> {g(wn, 'FV_TO_PEAK_WAR_SP')} | {g(wo, 'FV_TO_PEAK_WAR_RP')} -> {g(wn, 'FV_TO_PEAK_WAR_RP')} |")
    print()


def t_timing(old: str, new: str) -> None:
    print("## Timing: fv_calc per league (second run on the evaluated copy, this machine)\n")
    a = json.loads((eb.BASE / old / "timing.json").read_text())
    b = json.loads((eb.BASE / new / "timing.json").read_text())
    print("| league | before | after | ratio | pass (<= 2x) |")
    print("|---|---|---|---|---|")
    for lg in LEAGUES:
        r = b[lg] / a[lg]
        print(f"| {lg} | {a[lg]:.1f}s | {b[lg]:.1f}s | {r:.2f}x | {'yes' if r <= 2 else 'NO'} |")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["all", "tiers", "moves", "anchors", "penalties", "relievers", "spot", "roles", "board", "tails",
                                   "invariants", "surplus", "timing"])
    p.add_argument("--old", default="golden-pe5o")
    p.add_argument("--new", default="golden-pe5n")
    args = p.parse_args()
    if args.cmd == "timing":
        t_timing(args.old, args.new)
        return 0
    Ls = {lg: League(lg, args.old, args.new) for lg in LEAGUES}
    fns = {"tiers": t_tiers, "moves": t_moves, "anchors": t_anchors, "penalties": t_penalties, "relievers": t_relievers,
           "spot": t_spot, "roles": t_roles, "tails": t_tails, "invariants": t_invariants, "surplus": t_surplus}
    for name, fn in fns.items():
        if args.cmd in (name, "all"):
            fn(Ls)
    if args.cmd in ("board", "all"):
        t_board(Ls, args.old, args.new)
    if args.cmd == "all":
        t_timing(args.old, args.new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
