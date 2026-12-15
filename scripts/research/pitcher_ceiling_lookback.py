#!/usr/bin/env python3
"""Where do good MLB pitchers come from? Lookback check for the vMLB pitcher ceiling scarcity (research only; frozen data).

Before step 4 of ``.kiro/specs/pitcher-evaluation/``: vMLB pitcher prospects reach a 2-WAR ceiling at one per MLB starter
season at that level, hitters at 3.4 (``pitcher_imbalance_report.py``). Two explanations: future good pitchers come from
outside the prospect pool (the model is right about the pool), or their potentials are later raised beyond what a
gap-scaled revision allows (a model limit). Report only: nothing is tuned.

    lookback   MLB seasons at >= 2 WAR (pitchers and hitters): each player's earliest prospect snapshot, his potentials and
               ceiling then, whether later raised and by how much, and where the others came from
    dist       prospect potential ratings (P50 / P90 / P99 per tool) next to MLB pitchers' current ratings
    relief     of the >= 2 WAR reliever seasons, how many were starters as prospects (minor-league usage)
    all

    python3 scripts/research/pitcher_ceiling_lookback.py all [--baseline baseline-s112]

Definitions (``ratings_history`` has no level or role column, so both come from the stat tables):
- MLB season: top-level rows (``league_id IS NULL``), split 1. Pitcher WAR = (war + ra9war) / 2; starter = GS >= 50 % of G.
  Hitters: batting WAR of non-pitchers. Seasons: vMLB 2033-2034; PPL and eMLB their last two complete seasons.
- Prospect at a snapshot: age <= 25 at the snapshot and below the rookie limits (MLB AB < 130 and IP < 50) over the seasons
  completed before it (seasons before the snapshot's year; the snapshot's own season too from October on).
- Pitcher ceiling WAR = today's spine at the snapshot's potential stuff / movement tool / control, PBABIP and stamina of
  that snapshot, role of the MLB season, both tails bent (shrunk bottom anchor).
- Hitter ceiling: ``ceiling_score`` in ``ratings_history`` is on the model of its date (the same players' mean moves from
  47.9 to 34.7 in vMLB), so (ii) for hitters is a rank proxy: in the top X % of that snapshot's hitter prospect pool, where
  X = today's share of hitter prospects with ceiling WAR >= 2 (``pitcher_imbalance_report.py``: vMLB 8.7 %, PPL 21.8 %,
  eMLB 11.1 %).
- Raised: potential at the last snapshot up to the end of the MLB season minus the earliest prospect snapshot's, per tool.
  Gap-scaled revision moves a potential by a share of its gap (potential - current) each year, so a raise on a tool with
  no gap cannot happen in the model; "beyond the model" = raise / (gap x years) above the largest upward revision share
  the league's blended marginal at that age allows (or any raise on a zero gap).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import sqlite3
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pitcher_common as pc  # noqa: E402
from pitcher_dist_report import LEAGUES, ctx_for, with_spine  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as pr  # noqa: E402
from statsplusplus.evaluation import service  # noqa: E402

WAR2 = 2.0
ROOKIE_AB, ROOKIE_IP = 130, 50.0
SEASONS = {"vmlb": (2033, 2034)}                 # Thomas's window for vMLB; the others: last two complete seasons
HITTER_TOP_SHARE = {"vmlb": 0.087, "ppl": 0.218, "emlb": 0.111}
P_TOOLS = ("stuff", "movement", "control")
H_TOOLS = ("cntct", "gap", "pow", "eye")


def _q(values: Sequence[float], f: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(f * (len(s) - 1) + 0.5))] if s else float("nan")


def _date(s: str) -> _dt.date:
    return _dt.date.fromisoformat(s[:10])


def _age(dob: Optional[str], d: str) -> Optional[int]:
    if not dob:
        return None
    b, x = _date(dob), _date(d)
    return x.year - b.year - ((x.month, x.day) < (b.month, b.day))


def _pct(n: int, d: int) -> str:
    return f"{n} ({100.0 * n / d:.0f} %)" if d else "-"


class League:
    """Everything one league's checks read, loaded once."""

    def __init__(self, lg: str, baseline: str) -> None:
        self.lg = lg
        self.conn = pc.conn_for(lg, baseline)
        self.conn.row_factory = sqlite3.Row
        self.scale = pc.scale_for(lg, baseline)
        self.ctx, self.space = with_spine(ctx_for(baseline, "pe4b-after", lg), baseline, lg)
        self.rates = service.pitcher_tool_rates(self.ctx)
        self.tool = self.space.movement_tool
        c = self.conn
        self.players = {r["player_id"]: dict(r) for r in c.execute("SELECT player_id, name, pos, role, date_of_birth, level FROM players")}
        bat = c.execute("SELECT player_id, year, SUM(ab) ab, SUM(war) war FROM batting_stats WHERE league_id IS NULL AND split_id = 1 "
                        "GROUP BY player_id, year").fetchall()
        pit = c.execute("SELECT player_id, year, SUM(outs) outs, SUM(g) g, SUM(gs) gs, SUM((war + COALESCE(ra9war, war)) / 2.0) war "
                        "FROM pitching_stats WHERE league_id IS NULL AND split_id = 1 GROUP BY player_id, year").fetchall()
        self.mlb_ab: dict[int, dict[int, float]] = {}
        self.mlb_ip: dict[int, dict[int, float]] = {}
        self.hit_war: dict[tuple[int, int], float] = {}
        self.pit_season: dict[tuple[int, int], tuple[float, bool]] = {}
        for r in bat:
            self.mlb_ab.setdefault(r["player_id"], {})[r["year"]] = r["ab"] or 0
            self.hit_war[(r["player_id"], r["year"])] = r["war"] or 0.0
        for r in pit:
            self.mlb_ip.setdefault(r["player_id"], {})[r["year"]] = (r["outs"] or 0) / 3.0
            self.pit_season[(r["player_id"], r["year"])] = (r["war"] or 0.0, bool(r["g"]) and (r["gs"] or 0) >= 0.5 * r["g"])
        milb = c.execute("SELECT player_id, year, SUM(g) g, SUM(gs) gs FROM pitching_stats WHERE league_id IS NOT NULL AND split_id = 1 "
                         "GROUP BY player_id, year").fetchall()
        self.milb_usage = {(r["player_id"], r["year"]): (r["g"] or 0, r["gs"] or 0) for r in milb}
        years = sorted({y for (_, y) in self.pit_season} & {y for (_, y) in self.hit_war})
        tot = {y: sum(w for (p, yy), (w, _) in self.pit_season.items() if yy == y) + sum(w for (p, yy), w in self.hit_war.items() if yy == y)
               for y in years}
        full = [y for y in years if tot[y] >= 0.5 * max(tot.values())]
        self.seasons = SEASONS.get(lg, tuple(full[-2:]))
        self.hist: dict[int, list[dict[str, Any]]] = {}
        for r in c.execute("SELECT player_id, snapshot_date, stf, mov, hra, ctrl, pbabip, stm, pot_stf, pot_mov, pot_hra, pot_ctrl, "
                           "cntct, gap, pow, eye, pot_cntct, pot_gap, pot_pow, pot_eye, ceiling_score FROM ratings_history "
                           "ORDER BY snapshot_date"):
            self.hist.setdefault(r["player_id"], []).append(dict(r))
        self.dates = sorted({h["snapshot_date"] for rows in self.hist.values() for h in rows})

    def n(self, v: Any) -> Optional[float]:
        return norm_continuous(v, self.scale) if v is not None else None

    def is_pitcher(self, pid: int) -> bool:
        p = self.players.get(pid) or {}
        return p.get("pos") == 1 or p.get("role") in (11, 12, 13)

    def prospect_at(self, pid: int, d: str) -> Optional[bool]:
        """True / False, or None when the age is unknown. Over 25 is not a prospect."""
        age = _age((self.players.get(pid) or {}).get("date_of_birth"), d)
        if age is None:
            return None
        if age > 25:
            return False
        y = _date(d).year
        last = y if _date(d).month >= 10 else y - 1
        ab = sum(v for yy, v in (self.mlb_ab.get(pid) or {}).items() if yy <= last)
        ip = sum(v for yy, v in (self.mlb_ip.get(pid) or {}).items() if yy <= last)
        return ab < ROOKIE_AB and ip < ROOKIE_IP

    def tools(self, h: dict[str, Any], pot: bool) -> dict[str, Optional[float]]:
        k = "pot_" if pot else ""
        mv = h[k + ("hra" if self.tool == "hra" else "mov")]
        return {"stuff": self.n(h[k + "stf"]), "movement": self.n(mv), "control": self.n(h[k + "ctrl"])}

    def ceiling(self, h: dict[str, Any], sp: bool) -> Optional[float]:
        pot = self.tools(h, True)
        if any(v is None for v in pot.values()):
            return None
        return pr.peak_war(self.space, {**pot, "pbabip": self.n(h["pbabip"])}, sp, self.n(h["stm"]), bottom="shrunk")

    def max_upward_share(self, age: int, slot: int) -> float:
        """Largest upward revision share per year the league's blended marginal allows at ``age`` (rates version 8)."""
        m = self.rates.marginals_age.get(min(26, max(17, age)))
        vals = m[2 * slot + 1] if m else ()
        return max(vals) if vals else 0.0


# ---------------------------------------------------------------------------
# lookback
# ---------------------------------------------------------------------------

def _cohort(L: League, pitchers: bool) -> list[tuple[int, int, bool]]:
    """(player, season, starter) of the MLB seasons at >= 2 WAR in the league's window."""
    out = []
    if pitchers:
        for (pid, y), (w, sp) in L.pit_season.items():
            if y in L.seasons and w >= WAR2 and L.is_pitcher(pid):
                out.append((pid, y, sp))
    else:
        for (pid, y), w in L.hit_war.items():
            if y in L.seasons and w >= WAR2 and not L.is_pitcher(pid):
                out.append((pid, y, False))
    return sorted(out)


def _hitter_cut(L: League, d: str, cache: dict[str, float]) -> float:
    """The stored ceiling_score at the top ``HITTER_TOP_SHARE`` of the snapshot's hitter prospect pool."""
    if d not in cache:
        vals = [h["ceiling_score"] for pid, rows in L.hist.items() if not L.is_pitcher(pid)
                for h in rows if h["snapshot_date"] == d and h["ceiling_score"] and L.prospect_at(pid, d)]
        cache[d] = _q(vals, 1.0 - HITTER_TOP_SHARE[L.lg]) if vals else float("inf")
    return cache[d]


def lookback(L: League, pitchers: bool) -> dict[str, Any]:
    rows = []
    cut_cache: dict[str, float] = {}
    for pid, y, sp in _cohort(L, pitchers):
        end = f"{y}-12-31"
        hist = [h for h in L.hist.get(pid, []) if h["snapshot_date"] <= end]
        rec: dict[str, Any] = {"pid": pid, "season": y, "sp": sp, "name": (L.players.get(pid) or {}).get("name")}
        if not hist:
            rec["origin"] = "no ratings snapshot before the season's end"
            rows.append(rec)
            continue
        first = hist[0]
        pros = [h for h in hist if L.prospect_at(pid, h["snapshot_date"])]
        if not pros:
            d0 = first["snapshot_date"]
            fa = _age((L.players.get(pid) or {}).get("date_of_birth"), d0)
            last_done = _date(d0).year if _date(d0).month >= 10 else _date(d0).year - 1
            rook = all(sum(v for yy, v in (src.get(pid) or {}).items() if yy <= last_done) < lim
                       for src, lim in ((L.mlb_ab, ROOKIE_AB), (L.mlb_ip, ROOKIE_IP)))
            if fa is None:
                rec["origin"] = "age unknown"
            elif rook:
                rec["origin"] = "over 25 and still under the rookie limits at the first snapshot"
            else:
                rec["origin"] = "past the rookie limits at the first snapshot (MLB-established)"
            rows.append(rec)
            continue
        p0, last = pros[0], hist[-1]
        rec["origin"] = "prospect pool"
        rec["date"] = p0["snapshot_date"]
        age0 = _age((L.players.get(pid) or {}).get("date_of_birth"), p0["snapshot_date"]) or 25
        rec["age"] = age0
        years = max(0.25, (_date(last["snapshot_date"]) - _date(p0["snapshot_date"])).days / 365.25)
        if pitchers:
            cur0, pot0, pot1 = L.tools(p0, False), L.tools(p0, True), L.tools(last, True)
            if any(v is None for v in (*cur0.values(), *pot0.values(), *pot1.values())):
                rec["origin"] = "prospect pool (ratings incomplete)"
                rows.append(rec)
                continue
            rec["pot0"], rec["pot1"] = pot0, pot1
            rec["ceil0"] = L.ceiling(p0, sp)
            rec["ceil1"] = L.ceiling(last, sp)
            rec["raise"] = {t: pot1[t] - pot0[t] for t in P_TOOLS}            # type: ignore[operator]
            beyond = False
            for i, t in enumerate(P_TOOLS):
                up = rec["raise"][t]
                if up <= 0.5:
                    continue
                gap = max(0.0, pot0[t] - cur0[t])                             # type: ignore[operator]
                share = up / (gap * years) if gap > 0 else float("inf")
                if share > L.max_upward_share(age0, i):
                    beyond = True
            rec["beyond"] = beyond
        else:
            pot0 = {t: L.n(p0["pot_" + t]) for t in H_TOOLS}
            pot1 = {t: L.n(last["pot_" + t]) for t in H_TOOLS}
            rec["pot0"], rec["pot1"] = pot0, pot1
            rec["raise"] = {t: (pot1[t] - pot0[t]) if pot0[t] is not None and pot1[t] is not None else 0.0 for t in H_TOOLS}  # type: ignore[operator]
            # the first prospect snapshot with a stored ceiling (the earliest vMLB / eMLB snapshots have none)
            ph = next((h for h in pros if h["ceiling_score"]), None)
            rec["top0"] = ph is not None and ph["ceiling_score"] >= _hitter_cut(L, ph["snapshot_date"], cut_cache)
        rows.append(rec)
    return {"rows": rows}


def t_lookback(leagues: dict[str, League]) -> None:
    print("## Lookback: MLB seasons at >= 2 WAR and their earliest prospect snapshot\n")
    print("| league | group | seasons | player-seasons | in the prospect pool | (ii) ceiling >= 2 WAR then | (iii) a potential later raised | raised beyond gap-scaled revision | ceiling >= 2 WAR at the later potentials | reached 2 WAR ceiling only after the raise |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    detail: list[str] = []
    for lg, L in leagues.items():
        for pitchers, label in ((True, "pitchers"), (False, "hitters")):
            res = lookback(L, pitchers)
            rs = res["rows"]
            groups = [("SP", [r for r in rs if r["sp"]]), ("RP", [r for r in rs if not r["sp"]])] if pitchers else [("hitters", rs)]
            for g, sel in groups:
                pl = [r for r in sel if r["origin"] == "prospect pool"]
                raised = [r for r in pl if max(r["raise"].values()) >= 1.0]
                if pitchers:
                    c0 = sum(1 for r in pl if (r["ceil0"] or -9) >= WAR2)
                    beyond = sum(1 for r in pl if r["beyond"])
                    c1 = sum(1 for r in pl if (r["ceil1"] or -9) >= WAR2)
                    crossed = sum(1 for r in pl if (r["ceil0"] or -9) < WAR2 <= (r["ceil1"] or -9))
                    print(f"| {lg} | {g} | {', '.join(map(str, L.seasons))} | {len(sel)} | {_pct(len(pl), len(sel))} | {_pct(c0, len(pl))} | "
                          f"{_pct(len(raised), len(pl))} | {_pct(beyond, len(pl))} | {_pct(c1, len(pl))} | {crossed} |")
                else:
                    top = sum(1 for r in pl if r["top0"])
                    print(f"| {lg} | {g} | {', '.join(map(str, L.seasons))} | {len(sel)} | {_pct(len(pl), len(sel))} | {_pct(top, len(pl))} (rank proxy) | "
                          f"{_pct(len(raised), len(pl))} | - | - | - |")
            detail.append(_origins(lg, label, rs))
            if pitchers:
                detail.append(_raises(lg, rs))
    print()
    print("\n".join(detail))


def _origins(lg: str, label: str, rs: list[dict[str, Any]]) -> str:
    keys = sorted({r["origin"] for r in rs})
    lines = [f"\n### {lg} {label}: where the player-seasons came from\n", "| origin | player-seasons | share |", "|---|---|---|"]
    for k in keys:
        n = sum(1 for r in rs if r["origin"] == k)
        lines.append(f"| {k} | {n} | {100.0 * n / len(rs):.0f} % |")
    return "\n".join(lines)


def _raises(lg: str, rs: list[dict[str, Any]]) -> str:
    pl = [r for r in rs if r["origin"] == "prospect pool"]
    if not pl:
        return f"\n{lg}: no pitcher from the prospect pool in the window."
    lines = [f"\n### {lg} pitchers from the prospect pool: potentials then and later\n",
             "| player | season | role | first prospect snapshot | age | potential S / M / C then | later | ceiling WAR then -> later | beyond gap-scaled revision |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(pl, key=lambda r: -(r["ceil1"] or 0))[:25]:
        p0 = " / ".join(f"{r['pot0'][t]:.0f}" for t in P_TOOLS)
        p1 = " / ".join(f"{r['pot1'][t]:.0f}" for t in P_TOOLS)
        lines.append(f"| {r['name']} | {r['season']} | {'SP' if r['sp'] else 'RP'} | {r['date']} | {r['age']} | {p0} | {p1} | "
                     f"{r['ceil0']:+.2f} -> {r['ceil1']:+.2f} | {'yes' if r['beyond'] else 'no'} |")
    up = [max(r["raise"].values()) for r in pl]
    lines.append(f"\nLargest single-tool raise per pitcher: P50 {_q(up, .5):+.1f}, P90 {_q(up, .9):+.1f}, max {max(up):+.1f} points "
                 f"(20-80); {len(pl)} pitchers.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# dist
# ---------------------------------------------------------------------------

def t_dist(leagues: dict[str, League]) -> None:
    print("## Prospect potentials vs MLB pitchers' current ratings (20-80, latest snapshot)\n")
    print("Prospects: pitchers in `prospect_fv`. MLB pitchers: at least 20 MLB innings in the league's last season of the window.\n")
    print("| league | tool | prospects' potential P50 / P90 / P99 | MLB pitchers' current P50 / P90 / P99 | MLB starters' current P50 / P90 |")
    print("|---|---|---|---|---|")
    for lg, L in leagues.items():
        c = L.conn
        mv = "hra" if L.tool == "hra" else "mov"
        pros = c.execute(f"SELECT r.pot_stf, r.pot_{mv}, r.pot_ctrl FROM prospect_fv f JOIN players p USING(player_id) JOIN ratings r USING(player_id) "
                         "WHERE p.role IN (11, 12, 13)").fetchall()
        y = L.seasons[-1]
        mlb = [(pid, sp) for (pid, yy), (w, sp) in L.pit_season.items() if yy == y and (L.mlb_ip.get(pid) or {}).get(y, 0) >= 20]
        cur = {pid: r for pid, r in ((r[0], r[1:]) for r in c.execute(f"SELECT player_id, stf, {mv}, ctrl FROM ratings"))}
        for i, t in enumerate(P_TOOLS):
            pv = [L.n(r[i]) for r in pros if r[i] is not None]
            mv_ = [L.n(cur[pid][i]) for pid, _ in mlb if pid in cur and cur[pid][i] is not None]
            sv = [L.n(cur[pid][i]) for pid, sp in mlb if sp and pid in cur and cur[pid][i] is not None]
            f3 = lambda v: f"{_q(v, .5):.0f} / {_q(v, .9):.0f} / {_q(v, .99):.0f}"     # noqa: E731
            print(f"| {lg} | {t if t != 'movement' else L.tool} | {f3(pv)} | {f3(mv_)} | {_q(sv, .5):.0f} / {_q(sv, .9):.0f} |")
    print()


# ---------------------------------------------------------------------------
# relief
# ---------------------------------------------------------------------------

def t_relief(leagues: dict[str, League]) -> None:
    print("## Relievers at >= 2 WAR: starters as prospects?\n")
    print("`ratings_history` has no role label, so 'starter as a prospect' = minor-league usage: GS >= 50 % of minor-league games")
    print("over the seasons he was a prospect (by the definition above) in the stat tables.\n")
    print("| league | reliever seasons >= 2 WAR | with minor-league prospect seasons | starter usage as a prospect | reliever usage | no minor-league prospect data |")
    print("|---|---|---|---|---|---|")
    for lg, L in leagues.items():
        rp = [(pid, y) for pid, y, sp in _cohort(L, True) if not sp]
        sp_n = rp_n = none = 0
        for pid, y in rp:
            g = gs = 0
            for (p, yy), (gg, ss) in L.milb_usage.items():
                if p == pid and yy <= y and L.prospect_at(pid, f"{yy}-07-01"):
                    g, gs = g + gg, gs + ss
            if g == 0:
                none += 1
            elif gs >= 0.5 * g:
                sp_n += 1
            else:
                rp_n += 1
        print(f"| {lg} | {len(rp)} | {sp_n + rp_n} | {sp_n} | {rp_n} | {none} |")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["lookback", "dist", "relief", "all"])
    p.add_argument("--baseline", default="baseline-s112")
    args = p.parse_args()
    leagues = {lg: League(lg, args.baseline) for lg in LEAGUES}
    for name, fn in (("lookback", t_lookback), ("dist", t_dist), ("relief", t_relief)):
        if args.cmd in (name, "all"):
            fn(leagues)
    return 0


if __name__ == "__main__":
    sys.exit(main())
